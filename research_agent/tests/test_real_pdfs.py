"""Optional end-to-end regression for the exact authorized pilot PDFs.

Run with NSE_RESEARCH_TCS_PDF and NSE_RESEARCH_INFY_PDF pointing at the
original files outside the repository. No publisher bytes are committed.
All review records and the catalogue exist only in a temporary directory.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from nse_research.store import now

EXPECTED = {
    "TCS": ("NSE_RESEARCH_TCS_PDF", "abcb3a799b4c6d5fb8f8e4493171399feeb731229488a9d5cc0e938d98ff2726", 2),
    "INFY": ("NSE_RESEARCH_INFY_PDF", "b8408ec20269ffde30e564b4d117eca1a48d6b8062a4ce39669cde8fefcfadaf", 13),
}
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(all(os.environ.get(x[0]) for x in EXPECTED.values()),
                     "requires the two authorized original pilot PDFs")
class ExactPilotPDFTests(unittest.TestCase):
    def test_ingest_review_compare_exact_pdfs(self):
        with tempfile.TemporaryDirectory(prefix="nse-research-pdf-test-") as directory:
            work = Path(directory)
            cmd = [sys.executable, "-m", "nse_research", "--data-dir", str(work/"catalogue")]

            def call(*args, parse=True):
                p = subprocess.run(cmd + list(args), cwd=ROOT, check=True,
                                   capture_output=True, text=True, timeout=45)
                return json.loads(p.stdout) if parse else p.stdout

            before_import = now()
            reviews = []
            for symbol, (env, sha, page) in EXPECTED.items():
                path = Path(os.environ[env]).expanduser().resolve(strict=True)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha,
                                 "Different PDF version. Obtain its own independent source review.")
                result = call("ingest", symbol, str(path), "--authorization",
                              "User-supplied inputs for private validation only; no additional raw copy")
                self.assertTrue(result["inserted"])
                doc = result["document"]
                self.assertEqual(doc["sha256"], sha)
                self.assertEqual(doc["precision"], "unknown")
                self.assertIsNone(doc["published_bound"])
                self.assertIsNone(doc["publication_proof"])
                template = json.loads((ROOT/"docs"/"review_templates"/(symbol+".json")).read_text())
                # The template carries source values checked independently of
                # the pilot parser. This approval is confined to the disposable
                # validation database; it is not a user/operator production review.
                template.update(document_id=doc["id"], sha256=sha, reviewer="validation-"+symbol)
                self.assertEqual({c["metric"]: {k:c[k] for k in template["cells"][0]}
                                  for c in result["candidates"]},
                                 {c["metric"]: c for c in template["cells"]})
                self.assertEqual({c["page"] for c in result["candidates"]}, {page})
                repeat = call("ingest", symbol, str(path), "--authorization",
                              "Repeat exact-file validation only")
                self.assertFalse(repeat["inserted"])
                self.assertEqual(repeat["document"], doc)
                self.assertEqual(repeat["candidates"], result["candidates"])
                review = work/(symbol+".json")
                review.write_text(json.dumps(template))
                reviews.append((path, review))

            before_review = now()
            self.assertEqual(call("compare", "--as-of", before_import)["answer"]["status"], "abstained")
            initial = call("compare", "--as-of", before_review)
            self.assertEqual(initial["answer"]["status"], "abstained")
            self.assertEqual({g["reason"] for g in initial["answer"]["gaps"]}, {"unverified"})
            # With no approvals, reviewed numerical claims must not be returned.
            self.assertFalse(initial["facts"])
            for path, review in reviews:
                first = call("review", str(path), str(review))
                self.assertEqual(first, call("review", str(path), str(review)))
            self.assertEqual(initial, call("compare", "--as-of", before_review))

            cutoff = now()
            bundle = call("compare", "--as-of", cutoff)
            self.assertEqual(bundle, call("compare", "--as-of", cutoff))
            self.assertEqual(bundle["answer"]["status"], "answered")
            self.assertEqual(len(bundle["answer"]["claims"]), 4)
            self.assertEqual(len(bundle["documents"]), 2)
            self.assertEqual(len(bundle["cells"]), 4)
            self.assertFalse(bundle["answer"]["gaps"])
            actual = {}
            docs = {d["id"]:d for d in bundle["documents"]}
            cells = {c["id"]:c for c in bundle["cells"]}
            for fact in bundle["facts"]:
                symbol = docs[cells[fact["cell_id"]]["document_id"]]["symbol"]
                actual[symbol, fact["metric"]] = fact["value"]
            self.assertEqual(actual, {("TCS","revenue_operations"):"63437",
                                      ("TCS","profit_owners"):"12760",
                                      ("INFY","revenue_operations"):"42279",
                                      ("INFY","profit_owners"):"6921"})
            self.assertEqual(call("compare", "--mode", "public", "--as-of", cutoff)["answer"]["status"],
                             "abstained")
            rendered = call("compare", "--as-of", cutoff, "--format", "markdown", parse=False)
            for s in ("63437 [p. 2]", "12760 [p. 2]", "42279 [p. 13]", "6921 [p. 13]"):
                self.assertIn(s, rendered)
            # No copies of the financial PDFs or duplicate rows in the local database.
            import sqlite3
            with sqlite3.connect(work/"catalogue"/"research.sqlite3") as db:
                self.assertEqual(db.execute("SELECT count(*),count(raw) FROM documents").fetchone(), (2,0))
                self.assertEqual(db.execute("SELECT count(*) FROM candidates").fetchone()[0], 4)
                self.assertEqual(db.execute("SELECT count(*) FROM reviews").fetchone()[0], 2)
            print("\nExact-file end-to-end check:\n"+rendered.strip())
