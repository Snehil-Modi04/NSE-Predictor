"""Offline manifest preparation and opt-in, bounded secondary coverage pilot."""
import argparse
import fcntl
import hashlib
import importlib.metadata
import json
import multiprocessing
import os
import time
from collections import Counter
from pathlib import Path

from nse_research.pilot import canonical, digest, prepare, quarters, validate_manifest
from nse_research.supplementary import (METRICS, STATEMENTS, collect, coverage,
                                        latest_attempts, record_attempt, validate_directory)

DEFAULT_DIRECTORY = "~/.local/share/nse-research-secondary"
COLLECTOR_VERSION = 2
MAX_CONSECUTIVE_FAILURES = 3


def _worker(send, row, version):
    try:
        import yfinance as yf
        send.send(("ok", collect(row["symbol"], row["isin"], yf.Ticker, provider_version=version)))
    except Exception as exc:
        send.send(("error", type(exc).__name__))
    finally:
        send.close()


def fetch_bounded(row, version, timeout):
    ctx = multiprocessing.get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_worker, args=(send, row, version), daemon=True)
    process.start()
    send.close()
    try:
        if not recv.poll(timeout):
            return "error", "WorkerTimeout"
        try:
            return recv.recv()
        except EOFError:
            return "error", "WorkerExited"
    finally:
        recv.close()
        process.join(1)
        if process.is_alive():
            process.terminate()
            process.join(2)
        if process.is_alive():
            process.kill()
            process.join()


def report_payload(payload, window):
    issues = dict(payload["statement_errors"])
    missing_statements = [s for s in STATEMENTS if not any(r[2] is not None for r in payload["statements"].get(s, []))]
    if payload["currency"] is None:
        issues["currency"] = "UnknownCurrency"
    if payload["reported_symbol"] != payload["symbol"]:
        issues["identity"] = "ProviderSymbolUnconfirmed"
    return {"status": "partial" if issues or missing_statements else "collected",
            "currency": payload["currency"], "issues": issues,
            "empty_statements": missing_statements, "coverage": coverage(payload, window)}


def summarize(rows, attempts, window, run_id):
    counts = Counter(attempts.get(r["symbol"], {}).get("status", "unattempted") for r in rows)
    # Full planned denominator; no deletion of failed, missing or unmatched rows.
    target = len(rows) * len(window)
    sector_summary = {}
    for sector in sorted({r["sector"] for r in rows}):
        members = [r for r in rows if r["sector"] == sector]
        observed = [attempts.get(r["symbol"], {}) for r in members]
        sector_summary[sector] = {
            "planned": len(members),
            "status_counts": dict(Counter(a.get("status", "unattempted") for a in observed)),
            "metric_slots": {m: {"populated": sum(a.get("coverage", {}).get(STATEMENTS[0], {}).get("metric_coverage", {}).get(m, {}).get("populated", 0) for a in observed),
                                  "target": len(members) * len(window)} for m in METRICS}}
    return {"run_id": run_id, "planned_companies": len(rows), "window": window,
            "status_counts": dict(counts), "target_company_quarters": target,
            "metric_slots": {m: {"populated": sum(attempts.get(r["symbol"], {}).get("coverage", {}).get(STATEMENTS[0], {}).get("metric_coverage", {}).get(m, {}).get("populated", 0) for r in rows),
                                  "target": target} for m in METRICS},
            "statement_period_slots": {s: {"target": target, "with_any_value": sum(
                len(window) - len(c.get("missing_periods", window)) - len(c.get("empty_periods", []))
                for c in (attempts.get(r["symbol"], {}).get("coverage", {}).get(s, {}) for r in rows))} for s in STATEMENTS},
            "sector_summary": sector_summary,
            "evidence_status": "secondary_unverified_not_accuracy",
            "companies": [attempts.get(r["symbol"], {**r, "status": "unattempted"}) for r in rows]}


def run_pilot(manifest, raw, directory, authorization, window, version, label,
              *, fetch=fetch_bounded, timeout=60, delay=2, limit=50,
              retry_failed=False, pause=time.sleep, emit=lambda event: None):
    if not isinstance(authorization, str) or not authorization.strip():
        raise ValueError("document authorization covering automated access and retention before fetching")
    if not (1 <= limit <= 50 and 5 <= timeout <= 120 and 2 <= delay <= 60):
        raise ValueError("limits outside supported bounds")
    if len(window) != 8 or list(window) != quarters(window[-1]):
        raise ValueError("require eight consecutive quarter ends")
    rows = validate_manifest(manifest, raw)
    directory = validate_directory(directory)
    run_id = digest({"collector": COLLECTOR_VERSION, "manifest": manifest, "window": window,
                     "provider_version": version, "label": label,
                     "authorization_sha256": hashlib.sha256(authorization.encode()).hexdigest()})
    lock = os.open(directory / ".pilot.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        attempts = latest_attempts(directory, run_id)
        failures, fetched = 0, 0
        for row in rows:
            previous = attempts.get(row["symbol"])
            if previous and (previous["status"] == "collected" or not retry_failed):
                continue
            if fetched >= limit or failures >= MAX_CONSECUTIVE_FAILURES:
                break
            if fetched:
                pause(delay)
            kind, value = fetch(row, version, timeout)
            fetched += 1
            if kind == "ok":
                payload = value
                if payload["symbol"] != row["symbol"] or payload["isin"] != row["isin"]:
                    raise ValueError("worker returned different identity")
                result = report_payload(payload, window)
                rate_limited = "YFRateLimitError" in result["issues"].values()
                failures = failures + 1 if len(payload["statement_errors"]) == len(STATEMENTS) else 0
            else:
                payload = None
                result = {"status": "error", "error": value}
                rate_limited = value == "YFRateLimitError"
                failures += 1
            attempts[row["symbol"]] = record_attempt(directory, run_id, row, result, payload, authorization)
            emit({"event": "attempt", "symbol": row["symbol"], "status": result["status"]})
            if rate_limited:
                break
        return summarize(rows, attempts, window, run_id)
    finally:
        os.close(lock)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare", help="offline: bind the 50-symbol design to NSE registry bytes")
    prep.add_argument("--registry", required=True, type=Path)
    run = sub.add_parser("run", help="authorized live collection; no predictor or filing writes")
    run.add_argument("--registry", required=True, type=Path)
    run.add_argument("--manifest", required=True, type=Path)
    run.add_argument("--directory", default=DEFAULT_DIRECTORY)
    run.add_argument("--authorization", required=True, help="non-secret documented basis for automated access AND retention")
    run.add_argument("--end", required=True, help="fixed last quarter end (YYYY-MM-DD)")
    run.add_argument("--label", default="pilot-v1", help="reuse to resume; change deliberately for new observation run")
    run.add_argument("--timeout", type=int, default=60)
    run.add_argument("--delay", type=int, default=2)
    run.add_argument("--limit", type=int, default=50)
    run.add_argument("--retry-failed", action="store_true")
    args = p.parse_args(argv)
    try:
        raw = args.registry.read_bytes()
        if args.command == "prepare":
            output = prepare(raw)
        else:
            import sys
            manifest = json.loads(args.manifest.read_text())
            if not args.authorization.strip():
                raise ValueError("actual permission is required")
            version = importlib.metadata.version("yfinance")
            if version != "1.2.0":
                raise ValueError("pilot requires yfinance==1.2.0; changing versions requires separate validation")
            output = run_pilot(manifest, raw, args.directory, args.authorization,
                               quarters(args.end), version, args.label, timeout=args.timeout,
                               delay=args.delay, limit=args.limit, retry_failed=args.retry_failed,
                               emit=lambda event: print(canonical(event), file=sys.stderr, flush=True))
        print(json.dumps(output, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, importlib.metadata.PackageNotFoundError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
