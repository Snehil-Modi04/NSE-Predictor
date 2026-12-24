"""Retrieval and financial tool checks using synthetic and exact-file fixtures."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nse_research import store
from nse_research.parser import extract_pdf, PARSER_VERSION
from nse_research.profiles import PROFILES, WINDOW
from nse_research.retrieval import chunks, load_snapshot, search, bm25, rrf
from nse_research.research_tools import execute, required_periods
from test_pilot import pdf, EARLY, REVIEWED, LATER, NOW
from test_phase1b import attestation
from test_real_pdfs import EXPECTED, ROOT


def add(root, symbol, raw, receipt=None, review=None, real=False):
    cells = extract_pdf(raw, PROFILES[symbol], include_comparatives=True)
    with patch("nse_research.store.now", return_value=store.clock(receipt or store.now())):
        doc, _ = store.import_document(root, PROFILES[symbol], raw, cells,
                                       parser_version=PARSER_VERSION, authorization="Private fixture only")
    if review or real:
        a = (json.loads((ROOT/"docs"/"review_templates"/(symbol+"-quarters.json")).read_text())
             if real else attestation(doc, raw, cells, symbol))
        a.update(document_id=doc, sha256=store.digest(raw), reviewer="validation-fixture")
        with patch("nse_research.store.now", return_value=store.clock(review or store.now())):
            store.approve(root, raw, a)
    return doc


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.doc = add(self.root, "TCS", pdf("TCS"), EARLY, REVIEWED)
        add(self.root, "INFY", pdf("INFY", revenue=700, profit=70), EARLY, REVIEWED)

    def bundle(self, mode="observed", cutoff=LATER, periods=WINDOW):
        return load_snapshot(self.root, as_of=cutoff, mode=mode, symbols=["TCS","INFY"], periods=periods)

    def test_cutoff_filters_revoke(self):
        self.assertEqual(chunks(self.bundle(cutoff=EARLY), ["TCS"], WINDOW), [])
        self.assertEqual(chunks(self.bundle("public"), ["TCS"], WINDOW), [])
        p = chunks(self.bundle(), ["TCS"], ["2025-06-30"])
        self.assertEqual(len(p), 2)
        self.assertEqual(search("TCS revenue operations", p)[0]["chunk"]["metric"], "revenue_operations")
        self.assertEqual(search("zebra", p), [])
        store.revoke(self.root, self.doc)
        self.assertEqual(chunks(self.bundle(), ["TCS"], WINDOW), [])

    def test_conflict_excluded(self):
        add(self.root, "TCS", pdf("TCS", revenue=9999), EARLY, REVIEWED)
        p = chunks(self.bundle(), ["TCS"], ["2025-06-30"])
        self.assertFalse(any(c.metric=="revenue_operations" for c in p))
        self.assertTrue(any(g["reason"] == "conflict" for g in self.bundle()["answer"]["gaps"]))

    def test_rrf_and_backend_wiring(self):
        p = chunks(self.bundle(), ["TCS"], ["2025-06-30"])
        class Dense:
            def rank(self, _, passages):
                return [(c.id, float(c.metric=="profit_owners")) for c in passages]
        class Rerank:
            def rank(self, _, passages):
                return [(c.id, float(c.metric=="revenue_operations")) for c in passages]
        self.assertEqual(search("revenue", p, method="dense", dense=Dense())[0]["chunk"]["metric"], "profit_owners")
        self.assertEqual(search("revenue", p, method="reranked", dense=Dense(), reranker=Rerank())[0]["chunk"]["metric"], "revenue_operations")
        self.assertEqual(len(rrf([(p[0].id,1)], [(p[0].id,1),(p[1].id,1)])), 2)
        with self.assertRaises(ValueError):
            search("revenue", p, method="dense")
        with self.assertRaises(ValueError):
            chunks(self.bundle(), ["RELIANCE"], WINDOW)

    def test_tools(self):
        b = self.bundle()
        args = dict(symbols=["TCS","INFY"], periods=["2025-06-30"])
        r = execute(b, **args, operation="peer_difference")
        self.assertEqual(r["rows"][0]["value"], "534.00")
        self.assertEqual(len(r["rows"][0]["sources"]),2)
        r = execute(b, **args, operation="profit_revenue_ratio")
        self.assertEqual(r["rows"][1]["value"],"10.00")
        self.assertEqual(r["rows"][0]["metric"],"profit_revenue_ratio")
        self.assertIn("not operating margin",r["rows"][0]["formula"])
        self.assertEqual(required_periods(["2025-06-30"],"yoy"), ["2024-06-30","2025-06-30"])
        r = execute(b, symbols=["TCS"], periods=["2023-09-30"], operation="qoq")
        self.assertEqual(r["status"],"abstained")
        self.assertTrue(any(g["reason"]=="outside_window" for g in r["rows"][0]["gaps"]))
        self.assertEqual(execute(self.bundle("public"), **args)["status"],"abstained")

    def test_undefined_denominator(self):
        b = self.bundle()
        for f in b["facts"]:
            if f["metric"]=="revenue_operations":
                f["value"]="0"
        r = execute(b, symbols=["TCS"], periods=["2025-06-30"], operation="profit_revenue_ratio")
        self.assertEqual(r["rows"][0]["status"], "undefined")
        self.assertEqual(r["status"],"abstained")


@unittest.skipUnless(all(os.environ.get(x[0]) for x in EXPECTED.values()),"requires authorized exact original PDFs")
class RealRetrieval(unittest.TestCase):
    def test_exact_table_retrieval_and_calculation(self):
        with tempfile.TemporaryDirectory() as d:
            for symbol,(env,sha,_) in EXPECTED.items():
                raw=Path(os.environ[env]).read_bytes()
                self.assertEqual(store.digest(raw),sha)
                add(d,symbol,raw,real=True)
            b = load_snapshot(d,as_of=store.now(),mode="observed",symbols=["TCS","INFY"],periods=WINDOW)
            p=chunks(b,["TCS","INFY"],WINDOW)
            self.assertEqual(len(p),10)
            r=execute(b,symbols=["TCS","INFY"],periods=["2025-06-30"],operation="peer_difference")
            self.assertEqual(r["rows"][0]["value"],"21158.00")
            self.assertEqual({x["page"] for x in r["rows"][0]["sources"]},{2,13})
            hits=search("TCS revenue June 2025",chunks(b,["TCS"],["2025-06-30"]))
            self.assertEqual(hits[0]["chunk"]["metric"],"revenue_operations")
            print("V1 exact-file revenue difference: 21158.00 INR crore (two reviewed sources).")
