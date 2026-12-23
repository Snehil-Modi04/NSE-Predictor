"""Local CLI. Only explicit approved input paths, no autonomous network access."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from . import store
from .parser import MAX_BYTES, PARSER_VERSION
from .profiles import PROFILES, WINDOW, PERIOD_END, load_profile, profile_spec


def read_pdf(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES:
        raise ValueError("Invalid or oversized PDF")
    return raw


def extract_isolated(raw, symbol, include_comparatives=False, profile=None):
    # Separate process limits time and inherited environment. Full OS sandboxing is
    # deferred before any service accepts untrusted external PDFs.
    p = subprocess.run([sys.executable, "-m", "nse_research.worker", symbol] + (["--all-quarters"] if include_comparatives else []) + (["--profile-json", store.canonical(profile_spec(profile))] if profile else []), input=raw,
                       capture_output=True, timeout=25, check=False,
                       env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8"})
    if p.returncode != 0 or len(p.stdout) > 65536:
        raise ValueError("Parser rejected the PDF; no financial observations imported")
    return json.loads(p.stdout)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--data-dir", default=str(Path.home()/".local/share/nse-research-agent"))
    sub = a.add_subparsers(dest="cmd", required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("symbol", choices=PROFILES)
    ingest.add_argument("pdf", type=Path)
    ingest.add_argument("--authorization", required=True, help="Record basis for authorized local processing")
    ingest.add_argument("--retain-pdf", action="store_true", help="Only when permission also covers a private archival copy")
    ingest.add_argument("--all-quarters", action="store_true")
    ingest.add_argument("--profile", type=Path, help="Locally reviewed exact source layout JSON")
    ingest.add_argument("--supersedes", default=None)
    review = sub.add_parser("review")
    review.add_argument("pdf", type=Path)
    review.add_argument("attestation", type=Path)
    review.add_argument("--correction-notice", type=Path)
    compare = sub.add_parser("compare")
    compare.add_argument("--as-of", default=None)
    compare.add_argument("--mode", choices=("observed","public"), default="observed")
    compare.add_argument("--format", choices=("json","markdown"), default="json")
    compare.add_argument("--quarters", type=int, choices=(1,8), default=1)
    revoke = sub.add_parser("revoke")
    revoke.add_argument("document_id")
    args = a.parse_args(argv)
    try:
        if args.cmd == "ingest":
            raw = read_pdf(args.pdf)
            profile = load_profile(store.read_json(args.profile)) if args.profile else PROFILES[args.symbol]
            if profile.symbol != args.symbol:
                raise ValueError("Profile issuer mismatch")
            extracted = extract_isolated(raw, args.symbol, args.all_quarters, profile)
            doc, added = store.import_document(args.data_dir, profile, raw, extracted,
                                               parser_version=PARSER_VERSION, authorization=args.authorization,
                                               retain=args.retain_pdf, supersedes=args.supersedes)
            result = store.candidate_report(args.data_dir, doc)
            result["inserted"] = added
        elif args.cmd == "review":
            result = {"review_id": store.approve(args.data_dir, read_pdf(args.pdf),
                                                store.read_json(args.attestation), correction_notice=read_pdf(args.correction_notice) if args.correction_notice else None)}
        elif args.cmd == "compare":
            result = store.compare(args.data_dir, as_of=args.as_of or store.now(), mode=args.mode, quarter_ends=WINDOW if args.quarters==8 else (PERIOD_END,))
            schema = store.read_json(Path(__file__).resolve().parents[1]/"contracts/research.schema.json")
            Draft202012Validator(schema, format_checker=FormatChecker()).validate(result)
        else:
            store.revoke(args.data_dir, args.document_id)
            result = {"status": "excluded"}
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError, sqlite3.Error, ValidationError) as exc:
        print(f"Research request failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    if args.cmd == "compare" and args.format == "markdown":
        from .render import markdown
        print(markdown(result))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
