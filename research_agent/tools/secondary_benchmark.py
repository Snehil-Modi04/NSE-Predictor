"""Run a bounded coverage pilot on an operator-reviewed cross-sector CSV."""
import argparse
import csv
import json
import time
from nse_research.supplementary import collect, coverage, save

def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest", help="CSV: symbol,isin,sector; symbol includes .NS")
    p.add_argument("--directory", required=True)
    p.add_argument("--authorization", required=True)
    args = p.parse_args()
    if not args.authorization.strip():
        p.error("permitted use required before fetching")
    with open(args.manifest, newline="") as f:
        rows = list(csv.DictReader(f))
    if not 25 <= len(rows) <= 50 or len({r["isin"] for r in rows}) != len(rows) or len({r["symbol"] for r in rows}) != len(rows):
        p.error("require 25–50 distinct reviewed securities")
    if any(not r["sector"].strip() for r in rows):
        p.error("sector required")
    import yfinance as yf
    for row in rows:
        try:
            payload = collect(row["symbol"], row["isin"], yf.Ticker)
            digest = save(args.directory, payload, args.authorization)
            result = {"digest": digest, "currency": payload["currency"], "coverage": coverage(payload)}
        except Exception as exc:
            result = {"error": type(exc).__name__}
        print(json.dumps({**row, **result}), flush=True)
        time.sleep(2)

if __name__ == "__main__":
    main()
