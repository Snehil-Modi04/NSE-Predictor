"""Prespecified purposive coverage sample, not historical membership or inference."""
import calendar
import hashlib
import json
from collections import Counter
from datetime import date
from .discovery import registry, valid_isin

# Broad economic buckets chosen before evaluating the results. These are
# research labels, not a licensed exchange sector taxonomy or market-cap ranking.
BUCKETS = {
    "IT": "TCS INFY HCLTECH WIPRO TECHM",
    "Banks": "HDFCBANK ICICIBANK SBIN AXISBANK KOTAKBANK",
    "Pharma": "SUNPHARMA DRREDDY CIPLA DIVISLAB LUPIN",
    "Consumer staples": "HINDUNILVR ITC NESTLEIND BRITANNIA DABUR",
    "Automotive": "MARUTI M&M EICHERMOT BAJAJ-AUTO HEROMOTOCO",
    "Oil and gas": "RELIANCE ONGC IOC BPCL GAIL",
    "Metals and mining": "TATASTEEL JSWSTEEL HINDALCO JINDALSTEL NMDC",
    "Power": "NTPC POWERGRID TATAPOWER NHPC TORNTPOWER",
    "Industrial engineering": "LT SIEMENS ABB BHEL CGPOWER",
    "Cement": "ULTRACEMCO SHREECEM AMBUJACEM ACC DALBHARAT",
}
VERSION = "purposive-50-v1"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def prepare(raw):
    companies = registry(raw)
    by_symbol = {v["symbol"]: (isin, v) for isin, v in companies.items()}
    rows = []
    missing = []
    for sector, symbols in BUCKETS.items():
        for symbol in symbols.split():
            match = by_symbol.get(symbol)
            if not match or match[1]["series"] != "EQ":
                missing.append(symbol)
                continue
            isin, company = match
            rows.append({"symbol": symbol + ".NS", "isin": isin, "sector": sector,
                         "series": company["series"], "name": company["name"]})
    # Fail closed rather than making an outcome-dependent substitution.
    if missing:
        raise ValueError("pilot symbols missing from current EQ registry: " + ", ".join(missing))
    return {"version": VERSION, "registry_sha256": hashlib.sha256(raw).hexdigest(),
            "registry_series_counts": dict(Counter(v["series"] for v in companies.values())),
            "rows": rows}


def validate_manifest(manifest, raw):
    expected = prepare(raw)
    if manifest != expected:
        raise ValueError("manifest does not match the frozen sample and registry bytes")
    rows = expected["rows"]
    if len(rows) != 50 or len({r["isin"] for r in rows}) != 50 or not all(valid_isin(r["isin"]) for r in rows):
        raise ValueError("invalid pilot identities")
    return rows


def quarters(end, count=8):
    d = date.fromisoformat(end)
    if d.month not in (3, 6, 9, 12) or d.day != calendar.monthrange(d.year, d.month)[1]:
        raise ValueError("window end must be a calendar quarter end")
    if not 1 <= count <= 40:
        raise ValueError("invalid quarter count")
    result = []
    y, m = d.year, d.month
    for _ in range(count):
        result.append(date(y, m, calendar.monthrange(y, m)[1]).isoformat())
        m -= 3
        if m <= 0:
            y, m = y - 1, m + 12
    return list(reversed(result))
