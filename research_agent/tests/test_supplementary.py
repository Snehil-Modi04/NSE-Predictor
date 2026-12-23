import unittest
import tempfile
import sqlite3
from pathlib import Path
from nse_research.supplementary import save, coverage

class SecondaryTests(unittest.TestCase):
    def test_storage(self):
        payload = {"statements": {"income": [["2025-06-30", "Operating Revenue", 1.0], ["2025-06-30", "Net Income Common Stockholders", None]]}}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(save(d,payload,"test"),save(d,payload,"test"))
            with sqlite3.connect(Path(d)/"secondary.sqlite3") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0],1)
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("DELETE FROM snapshots")
            self.assertEqual(coverage(payload)["income"]["populated"],1)
            self.assertEqual(coverage(payload)["income"]["owner_profit_periods"],[])
            with self.assertRaises(ValueError):
                save(d,payload,"")
