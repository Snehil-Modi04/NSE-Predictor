"""Isolated secondary-source snapshots; never historical filing evidence."""
import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from .discovery import valid_isin

STATEMENTS = ("quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow")

def normalize(frame):
    if not frame.index.is_unique or not frame.columns.is_unique:
        raise ValueError("ambiguous statement axes")
    rows = []
    for period in frame.columns:
        for metric in frame.index:
            value = frame.loc[metric, period]
            if isinstance(value, bool):
                raise ValueError("boolean financial value")
            number = float(value)
            if math.isinf(number):
                raise ValueError("infinite financial value")
            rows.append([period.date().isoformat(), str(metric),
                         None if math.isnan(number) else number])
    return sorted(rows)

def collect(symbol, isin, ticker_factory):
    if not valid_isin(isin) or not symbol or not symbol.endswith(".NS"):
        raise ValueError("invalid NSE identity")
    ticker = ticker_factory(symbol)
    currency = ticker.info.get("financialCurrency")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
        raise ValueError("unknown financial currency")
    return {"provider": "yahoo", "symbol": symbol, "isin": isin,
            "identity_status": "operator_mapped_unverified",
            "currency": currency.upper(), "status": "secondary_unverified",
            "public_at": None,
            "statements": {name: normalize(getattr(ticker, name)) for name in STATEMENTS}}

def save(directory, payload, authorization):
    if not authorization.strip():
        raise ValueError("document permitted use first")
    directory = Path(directory).expanduser().resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.stat().st_mode & 0o077:
        raise ValueError("use a private directory")
    path = directory / "secondary.sqlite3"
    if path.is_symlink():
        raise ValueError("symlink database")
    import os
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    if path.stat().st_mode & 0o077:
        raise ValueError("use a private database")
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (digest TEXT PRIMARY KEY, observed_at TEXT NOT NULL, payload TEXT NOT NULL, authorization TEXT NOT NULL)")
        db.execute("CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON snapshots BEGIN SELECT RAISE(ABORT,'immutable'); END")
        db.execute("CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON snapshots BEGIN SELECT RAISE(ABORT,'immutable'); END")
        db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?)",
                   (digest, datetime.now(timezone.utc).isoformat(), raw, authorization))
    return digest

def coverage(payload):
    result = {}
    for name, rows in payload["statements"].items():
        periods = sorted({r[0] for r in rows})
        result[name] = {"periods": periods, "cells": len(rows),
                        "populated": sum(r[2] is not None for r in rows),
                        "revenue_periods": sorted({r[0] for r in rows if r[1] in ("Operating Revenue", "Total Revenue") and r[2] is not None}),
                        "owner_profit_periods": sorted({r[0] for r in rows if r[1] == "Net Income Common Stockholders" and r[2] is not None})}
    return result
