import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from nse_research.discovery import registry, valid_isin
from nse_research.pilot import BUCKETS, prepare, quarters, validate_manifest
from nse_research.supplementary import collect, coverage, normalize, save, STATEMENTS
from tools.secondary_benchmark import run_pilot


def fake_registry():
    # Synthetic ISINs solely for testing; never use these for exchange identity.
    lines = ["SYMBOL,NAME OF COMPANY, SERIES,ISIN NUMBER"]
    for i, symbol in enumerate(s for bucket in BUCKETS.values() for s in bucket.split()):
        stem = f"INE{i:08d}"
        isin = next(stem + str(n) for n in range(10) if valid_isin(stem + str(n)))
        lines.append(f"{symbol},Synthetic company {i},EQ,{isin}")
    for i, series in enumerate(("BE", "BZ"), 100):
        stem = f"INE{i:08d}"
        isin = next(stem + str(n) for n in range(10) if valid_isin(stem + str(n)))
        lines.append(f"TEST{i},Synthetic company {i},{series},{isin}")
    return ("\n".join(lines) + "\n").encode()


class Axis(list):
    @property
    def is_unique(self):
        return len(set(self)) == len(self)


class Frame:
    def __init__(self, records):
        self.index = Axis(dict.fromkeys(k[0] for k in records))
        self.columns = Axis(dict.fromkeys(k[1] for k in records))
        self.loc = records


class Tests(unittest.TestCase):
    def setUp(self):
        self.raw = fake_registry()
        self.manifest = prepare(self.raw)
        self.window = quarters("2025-06-30")

    def payload(self, row):
        return {"symbol": row["symbol"], "isin": row["isin"], "reported_symbol": row["symbol"],
                "currency": "INR", "statement_errors": {}, "public_at": None,
                "status": "secondary_unverified",
                "statements": {s: [["2025-06-30", "Operating Revenue", 10],
                                   ["2025-06-30", "Total Revenue", None]] for s in STATEMENTS}}

    def test_registry_and_manifest(self):
        self.assertEqual(len(registry(self.raw)), 52)
        self.assertEqual(self.manifest["registry_series_counts"], {"EQ": 50, "BE": 1, "BZ": 1})
        self.assertEqual(len(validate_manifest(self.manifest, self.raw)), 50)
        self.assertEqual({s: sum(r["sector"] == s for r in self.manifest["rows"]) for s in BUCKETS},
                         {s: 5 for s in BUCKETS})
        changed = json.loads(json.dumps(self.manifest))
        changed["rows"][0]["isin"] = changed["rows"][1]["isin"]
        with self.assertRaises(ValueError):
            validate_manifest(changed, self.raw)
        with self.assertRaises(ValueError):
            prepare(self.raw.replace(b"TCS,", b"WRONG,"))
        with self.assertRaises(ValueError):
            validate_manifest(self.manifest, self.raw + b"\n")
        with self.assertRaises(ValueError):
            registry(b"SYMBOL,SERIES\nTCS,EQ\n")

    def test_window(self):
        self.assertEqual(self.window, ["2023-09-30", "2023-12-31", "2024-03-31", "2024-06-30",
                                       "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30"])
        with self.assertRaises(ValueError):
            quarters("2025-05-31")

    def test_normalization_and_missing_cells(self):
        day = date(2025, 6, 30)
        self.assertEqual(normalize(Frame({("Operating Revenue", day): 123,
                                          ("Total Revenue", day): float("nan")})),
                         [["2025-06-30", "Operating Revenue", 123], ["2025-06-30", "Total Revenue", None]])
        for bad in (True, "100", float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                normalize(Frame({("Revenue", day): bad}))
        row = self.manifest["rows"][0]
        c = coverage(self.payload(row), self.window)[STATEMENTS[0]]
        self.assertEqual(len(c["missing_periods"]), 7)
        self.assertEqual(c["metric_coverage"]["Operating Revenue"]["populated"], 1)
        self.assertEqual(c["metric_coverage"]["Total Revenue"]["populated"], 0)
        self.assertEqual(c["metric_coverage"]["Total Revenue"]["null"], ["2025-06-30"])

    def test_provider_partial(self):
        class FakeTicker:
            info = {"symbol": "INFY.NS", "financialCurrency": "USD"}
            quarterly_income_stmt = Frame({("Operating Revenue", date(2025, 6, 30)): 1})
            quarterly_balance_sheet = Frame({})
            @property
            def quarterly_cashflow(self):
                raise RuntimeError("not available")
        row = self.manifest["rows"][1]
        result = collect(row["symbol"], row["isin"], lambda _: FakeTicker(), provider_version="test")
        self.assertEqual(result["currency"], "USD")
        self.assertIsNone(result["public_at"])
        self.assertEqual(result["statement_errors"], {"quarterly_cashflow": "RuntimeError"})
        self.assertEqual(result["provider_version"], "test")

    def test_resume_and_full_denominator(self):
        calls = []
        def fetch(row, version, timeout):
            calls.append(row["symbol"])
            return "ok", self.payload(row)
        with tempfile.TemporaryDirectory() as d:
            def run(**kw):
                return run_pilot(self.manifest, self.raw, d, "synthetic-only", self.window,
                                 "test", "run", fetch=fetch, pause=lambda _: None, **kw)
            first = run(limit=2)
            self.assertEqual(first["status_counts"], {"collected": 2, "unattempted": 48})
            self.assertEqual(first["metric_slots"]["Operating Revenue"], {"populated": 2, "target": 400})
            full = run()
            self.assertEqual(len(calls), 50)
            self.assertEqual(full["status_counts"], {"collected": 50})
            self.assertEqual(full["statement_period_slots"][STATEMENTS[0]], {"target": 400, "with_any_value": 50})
            self.assertEqual(run(), full)
            with sqlite3.connect(Path(d)/"secondary.sqlite3") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM pilot_attempts").fetchone()[0], 50)
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("DELETE FROM pilot_attempts")

    def test_authorization_retry_and_rate_limit(self):
        calls = []
        def fetch(row, version, timeout):
            calls.append(row["symbol"])
            return "error", "YFRateLimitError"
        with tempfile.TemporaryDirectory() as d:
            def run(auth="synthetic", **kw):
                return run_pilot(self.manifest, self.raw, d, auth, self.window,
                                 "test", "run", fetch=fetch, pause=lambda _: None, **kw)
            with self.assertRaises(ValueError):
                run(auth="")
            self.assertEqual(calls, [])
            self.assertEqual(run()["status_counts"], {"error": 1, "unattempted": 49})
            self.assertEqual(run(retry_failed=True)["status_counts"], {"error": 1, "unattempted": 49})
            self.assertEqual(calls[0], calls[1])

    def test_error_budget_and_new_observation_run(self):
        calls = []
        def fetch(row, version, timeout):
            calls.append(row["symbol"])
            return "error", "WorkerTimeout"
        with tempfile.TemporaryDirectory() as d:
            def run(label):
                return run_pilot(self.manifest, self.raw, d, "synthetic", self.window,
                                 "test", label, fetch=fetch, pause=lambda _: None)
            first = run("first")
            self.assertEqual(first["status_counts"], {"error": 3, "unattempted": 47})
            self.assertEqual(first["metric_slots"]["Operating Revenue"]["target"], 400)
            second = run("second")
            self.assertNotEqual(first["run_id"], second["run_id"])
            self.assertEqual(calls[:3], calls[3:])

    def test_directory_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"research.sqlite3").touch()
            with self.assertRaises(ValueError):
                save(d, {}, "synthetic")
        with self.assertRaises(ValueError):
            save(Path(__file__).resolve().parents[1]/"private-test", {}, "synthetic")
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"secondary.sqlite3").symlink_to(Path(d)/"elsewhere")
            with self.assertRaises(OSError):
                save(d, {}, "synthetic")
