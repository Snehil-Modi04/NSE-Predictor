"""Isolated secondary-source snapshots; never historical filing evidence."""
import hashlib
import json
import math
import os
import sqlite3
import stat
from contextlib import contextmanager, closing
from datetime import date, datetime, timezone
from numbers import Real
from pathlib import Path

from .discovery import valid_isin

STATEMENTS = ("quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow")
METRICS = ("Total Revenue", "Operating Revenue", "Net Income", "Net Income Common Stockholders", "Operating Income", "Gross Profit")
SCHEMA_VERSION = 2


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize(frame):
    if not frame.index.is_unique or not frame.columns.is_unique:
        raise ValueError("ambiguous statement axes")
    rows = []
    seen = set()
    for period in frame.columns:
        if not isinstance(period, date):
            raise ValueError("invalid reporting period")
        day = (period.date() if isinstance(period, datetime) else period).isoformat()
        if day == "NaT":
            raise ValueError("invalid reporting period")
        for metric in frame.index:
            if not isinstance(metric, str) or not metric.strip() or (day, metric) in seen:
                raise ValueError("ambiguous normalized metric")
            seen.add((day, metric))
            value = frame.loc[metric, period]
            if value is None:
                number = None
            elif isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError("non-numeric financial value")
            elif math.isnan(value):
                number = None
            elif math.isinf(value):
                raise ValueError("infinite financial value")
            else:
                # Preserve Python integer values when the provider has them.
                number = value.item() if hasattr(value, "item") else value
            rows.append([day, metric, number])
    return sorted(rows)


def collect(symbol, isin, ticker_factory, *, provider_version="unknown"):
    if not valid_isin(isin) or not isinstance(symbol, str) or not symbol.endswith(".NS"):
        raise ValueError("invalid NSE identity")
    ticker = ticker_factory(symbol)
    info = ticker.info
    currency = info.get("financialCurrency")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        currency = None
    statements, errors = {}, {}
    for name in STATEMENTS:
        try:
            statements[name] = normalize(getattr(ticker, name))
        except Exception as exc:
            statements[name] = []
            errors[name] = type(exc).__name__
    return {"schema_version": SCHEMA_VERSION, "provider": "yahoo",
            "provider_version": provider_version,
            "source_url": "https://finance.yahoo.com/quote/" + symbol + "/financials/",
            "symbol": symbol, "isin": isin,
            "reported_symbol": info.get("symbol") if isinstance(info.get("symbol"), str) else None,
            "identity_status": "operator_mapped_unverified",
            "currency": currency.upper() if currency else None,
            "status": "secondary_unverified", "public_at": None,
            "statement_errors": errors, "statements": statements}


def validate_directory(directory):
    directory = Path(directory).expanduser().resolve()
    repo = Path(__file__).resolve().parents[2]
    official = (Path.home() / ".local/share/nse-research-agent").resolve()
    if directory == repo or repo in directory.parents or directory == official or official in directory.parents:
        raise ValueError("use a private secondary directory outside repository and official catalogue")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.stat().st_mode & 0o077 or directory.stat().st_uid != os.getuid():
        raise ValueError("use a private owned directory")
    if (directory / "research.sqlite3").exists():
        raise ValueError("verified catalogue directory cannot hold secondary data")
    return directory


@contextmanager
def database(directory):
    directory = validate_directory(directory)
    path = directory / "secondary.sqlite3"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077 or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise ValueError("use a private owned regular database")
    finally:
        os.close(fd)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (digest TEXT PRIMARY KEY, observed_at TEXT NOT NULL, payload TEXT NOT NULL, authorization TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS pilot_attempts (id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, symbol TEXT NOT NULL, observed_at TEXT NOT NULL, digest TEXT REFERENCES snapshots(digest), report TEXT NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS attempts_run_symbol ON pilot_attempts(run_id,symbol,id)")
        for table in ("snapshots", "pilot_attempts"):
            for op in ("UPDATE", "DELETE"):
                db.execute(f"CREATE TRIGGER IF NOT EXISTS secondary_{table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable'); END")
        yield db


def _save(db, payload, authorization):
    if not isinstance(authorization, str) or not authorization.strip():
        raise ValueError("document permitted use first")
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode()).hexdigest()
    db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?)", (digest, now(), raw, authorization))
    return digest


def save(directory, payload, authorization):
    with database(directory) as db:
        return _save(db, payload, authorization)


def record_attempt(directory, run_id, row, report, payload, authorization):
    with database(directory) as db:
        content_hash = _save(db, payload, authorization) if payload is not None else None
        report = {**row, **report, "digest": content_hash, "observed_at": now()}
        db.execute("INSERT INTO pilot_attempts(run_id,symbol,observed_at,digest,report) VALUES (?,?,?,?,?)",
                   (run_id, row["symbol"], report["observed_at"], content_hash,
                    json.dumps(report, allow_nan=False, sort_keys=True)))
    return report


def latest_attempts(directory, run_id):
    with database(directory) as db:
        rows = db.execute("SELECT symbol,report FROM pilot_attempts WHERE run_id=? ORDER BY id", (run_id,))
        return {symbol: json.loads(report) for symbol, report in rows}


def coverage(payload, window=None):
    result = {}
    for name, rows in payload["statements"].items():
        periods = sorted({r[0] for r in rows})
        target = periods if window is None else list(window)
        by_cell = {(r[0], r[1]): r[2] for r in rows}
        metrics = METRICS if name == STATEMENTS[0] else ()
        result[name] = {
            "periods": periods, "cells": len(rows),
            "populated": sum(r[2] is not None for r in rows),
            "revenue_label_union_periods": sorted({r[0] for r in rows if r[1] in ("Operating Revenue", "Total Revenue") and r[2] is not None}),
            "owner_profit_periods": sorted({r[0] for r in rows if r[1] == "Net Income Common Stockholders" and r[2] is not None}),
            "target_periods": target,
            "missing_periods": [p for p in target if p not in periods],
            "empty_periods": [p for p in target if p in periods and not any(r[0] == p and r[2] is not None for r in rows)],
            "metric_coverage": {m: {"populated": sum(by_cell.get((p, m)) is not None for p in target),
                                     "target": len(target),
                                     "missing": [p for p in target if (p, m) not in by_cell],
                                     "null": [p for p in target if (p, m) in by_cell and by_cell[p, m] is None]}
                                for m in metrics},
        }
    return result
