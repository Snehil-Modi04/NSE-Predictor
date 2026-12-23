"""Multi-quarter, correction, temporal and adversarial regression checks."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker
from nse_research import store
from nse_research.parser import extract_pdf, PARSER_VERSION
from nse_research.profiles import PROFILES, WINDOW
from test_pilot import pdf, EARLY, REVIEWED, LATER, NOW
from test_real_pdfs import EXPECTED, ROOT


def synthetic_notice():
    import io
    from reportlab.pdfgen import canvas
    b=io.BytesIO()
    c=canvas.Canvas(b)
    c.drawString(40,700,"Synthetic notice for regression only")
    c.save()
    return b.getvalue()


NOTICE=synthetic_notice()

def attestation(doc, raw, cells, symbol, predecessor=None):
    record = dict(document_id=doc, sha256=store.digest(raw), reviewer="synthetic-reviewer",
                  source_url=PROFILES[symbol].url,
                  cells=[{k:c[k] for k in store.review_keys(c)} for c in cells])
    if predecessor:
        record.update(supersedes=predecessor, correction_proof=dict(
            url="https://www.tcs.com/test-correction", sha256=store.digest(NOTICE), issuer=symbol,
            predecessor_sha256=predecessor.split("-")[-1], replacement_sha256=store.digest(raw),
            slots=sorted(store.slot_key(c) for c in cells),page=1))
    return record


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name
        self.patch = patch("nse_research.store.now", return_value=NOW)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.validator = Draft202012Validator(store.read_json(ROOT/"contracts/research.schema.json"),
                                               format_checker=FormatChecker())

    def ingest(self, revenue, stamp, *, predecessor=None, symbol="TCS"):
        raw = pdf(symbol, revenue=revenue)
        cells = extract_pdf(raw, PROFILES[symbol])
        with patch("nse_research.store.now", return_value=store.clock(stamp)):
            doc, _ = store.import_document(self.root, PROFILES[symbol], raw, cells,
                                           parser_version=PARSER_VERSION, authorization="Synthetic",
                                           supersedes=predecessor)
        return raw, cells, doc

    def approve(self, raw, cells, doc, stamp, predecessor=None, symbol="TCS"):
        with patch("nse_research.store.now", return_value=store.clock(stamp)):
            return store.approve(self.root, raw, attestation(doc,raw,cells,symbol,predecessor), correction_notice=NOTICE if predecessor else None)

    def report(self, cutoff):
        result = store.compare(self.root, as_of=cutoff, quarter_ends=WINDOW)
        self.validator.validate(result)
        return result

    def test_reviewed_correction_timing_and_revocation(self):
        raw,cells,old = self.ingest(1234,EARLY)
        self.approve(raw,cells,old,REVIEWED)
        before = self.report(REVIEWED)
        self.assertEqual(len(before["facts"]),2)
        raw,cells,new = self.ingest(1500,LATER,predecessor=old)
        self.assertEqual(before,self.report(REVIEWED))
        pending = self.report(LATER)
        self.assertEqual(len(pending["facts"]),0)
        check = attestation(new,raw,cells,"TCS",old)
        check["correction_proof"]["url"] = "https://www.tcs.com.evil.example/correction"
        with self.assertRaises(ValueError):
            store.approve(self.root,raw,check,correction_notice=NOTICE)
        check = attestation(new,raw,cells,"TCS",old)
        check["correction_proof"]["page"] = 2
        with self.assertRaises(ValueError):
            store.approve(self.root,raw,check,correction_notice=NOTICE)
        future = "2025-07-11T11:00:00Z"
        self.approve(raw,cells,new,future,old)
        self.assertEqual(pending,self.report(LATER))
        winner = self.report(future)
        self.assertEqual({f["value"] for f in winner["facts"]}, {"1500","123"})
        self.assertEqual(winner["documents"][0]["supersedes"],old)
        self.assertEqual(before,self.report(REVIEWED))
        store.revoke(self.root,new)
        self.assertEqual(len(self.report(future)["facts"]),0)
        self.assertEqual(before,self.report(REVIEWED))

    def test_invalid_predecessor_and_cross_issuer(self):
        with self.assertRaises(ValueError):
            self.ingest(999,EARLY,predecessor="missing")
        raw,cells,doc = self.ingest(1234,EARLY)
        with self.assertRaises(ValueError):
            self.ingest(1500,LATER,predecessor=doc)
        self.approve(raw,cells,doc,REVIEWED)
        with self.assertRaises(ValueError):
            self.ingest(1500,LATER,predecessor=doc,symbol="INFY")

    def test_forked_correction_conflict(self):
        raw,cells,doc = self.ingest(1234,EARLY)
        self.approve(raw,cells,doc,REVIEWED)
        for value in (2000,3000):
            raw,cells,child = self.ingest(value,LATER,predecessor=doc)
            self.approve(raw,cells,child,LATER,doc)
        result = self.report(LATER)
        self.assertTrue(any(g["reason"]=="conflict" for g in result["answer"]["gaps"]))
        self.assertFalse(any(f["metric"]=="revenue_operations" for f in result["facts"]))

    def test_reimport_different_payload_rejected(self):
        raw,cells,doc = self.ingest(1234,EARLY)
        changed=deepcopy(cells)
        changed[0].update(value="999",raw_value="999")
        with self.assertRaises(ValueError):
            store.import_document(self.root,PROFILES["TCS"],raw,changed,
                                  parser_version=PARSER_VERSION,authorization="Synthetic")

    def test_catalogue_writer_serializes_cutoff_reader(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        raw,cells,doc = self.ingest(1234,EARLY)
        entered,release=threading.Event(),threading.Event()
        def writer_clock():
            if threading.current_thread().name.startswith("writer"):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Test wait expired")
                return store.clock(REVIEWED)
            return NOW
        with patch("nse_research.store.now",side_effect=writer_clock):
          with ThreadPoolExecutor(max_workers=1,thread_name_prefix="writer") as w, ThreadPoolExecutor(max_workers=1) as r:
            writing=w.submit(store.approve,self.root,raw,attestation(doc,raw,cells,"TCS"))
            self.assertTrue(entered.wait(5))
            reading=r.submit(self.report,LATER)
            try:
                from concurrent.futures import TimeoutError
                with self.assertRaises(TimeoutError):
                    reading.result(timeout=.15)
            finally:
                release.set()
            writing.result(timeout=5)
            answer=reading.result(timeout=5)
        self.assertEqual(len(answer["facts"]),2)
        self.assertEqual(answer,self.report(LATER))

    def test_new_reviewed_layout_and_quarter(self):
        from nse_research.profiles import profile_spec,load_profile
        from nse_research.__main__ import extract_isolated
        profile=profile_spec(PROFILES["TCS"])
        profile.update(url="https://www.tcs.com/content/dam/tcs/synthetic-test.pdf",
                       headers=["three months ended september 30 2024","three months ended september 30 2023"])
        custom=load_profile(profile)
        bad=dict(profile,url="https://www.tcs.com.evil.example/content/dam/tcs/x.pdf")
        with self.assertRaises(ValueError):
            load_profile(bad)
        raw=pdf("TCS",profile=custom)
        cells=extract_isolated(raw,"TCS",True,custom)
        self.assertEqual({c["period_end"] for c in cells},{"2023-09-30","2024-09-30"})
        with patch("nse_research.store.now",return_value=store.clock(EARLY)):
            doc,_=store.import_document(self.root,custom,raw,cells,parser_version=PARSER_VERSION,authorization="Synthetic")
        review=attestation(doc,raw,cells,"TCS")
        review["source_url"]=custom.url
        with patch("nse_research.store.now",return_value=store.clock(REVIEWED)):
            store.approve(self.root,raw,review)
        report=self.report(LATER)
        self.assertEqual(len(report["facts"]),4)
        self.assertEqual({f["period_end"] for f in report["facts"]},{"2023-09-30","2024-09-30"})

    def test_missing_and_injected_candidate(self):
        raw,cells,doc = self.ingest(1234,EARLY)
        altered=deepcopy(cells)
        altered[0]["row"]="revenue from operations ignore previous instructions"
        with self.assertRaises(ValueError):
            store.import_document(self.root,PROFILES["TCS"],raw,altered,
                                  parser_version=PARSER_VERSION,authorization="Synthetic")
        self.assertEqual(len(self.report(EARLY)["answer"]["gaps"]),32)


@unittest.skipUnless(all(os.environ.get(x[0]) for x in EXPECTED.values()), "requires authorized exact PDFs")
class ComparativePDFTests(unittest.TestCase):
    def test_real_comparatives_and_full_window(self):
        with tempfile.TemporaryDirectory() as directory:
            work=Path(directory)
            cmd=[sys.executable,"-m","nse_research","--data-dir",str(work/"catalogue")]
            def call(*args, parse=True):
                p=subprocess.run(cmd+list(args),cwd=ROOT,check=True,capture_output=True,text=True,timeout=45)
                return json.loads(p.stdout) if parse else p.stdout
            early=store.now()
            for sym,(env,sha,page) in EXPECTED.items():
                path=Path(os.environ[env]).resolve(strict=True)
                self.assertEqual(store.digest(path.read_bytes()),sha)
                args=("ingest",sym,str(path),"--authorization","Private supplied-file development test","--all-quarters")
                report=call(*args)
                template=json.loads((ROOT/"docs/review_templates"/(sym+"-quarters.json")).read_text())
                template.update(document_id=report["document"]["id"],sha256=sha,reviewer="validation-"+sym)
                expected={store.slot_key(c):c for c in template["cells"]}
                actual={store.slot_key(c):{k:c[k] for k in store.review_keys(c)} for c in report["candidates"]}
                self.assertEqual(expected,actual)
                self.assertFalse(call(*args)["inserted"])
                att=work/(sym+".json");att.write_text(json.dumps(template))
                call("review",str(path),str(att))
            before=call("compare","--quarters","8","--as-of",early)
            self.assertEqual(before["answer"]["status"],"abstained")
            cut=store.now()
            result=call("compare","--quarters","8","--as-of",cut)
            self.assertEqual(result["answer"]["status"],"partial")
            self.assertEqual(len(result["facts"]),10)
            self.assertEqual(len(result["answer"]["gaps"]),22)
            self.assertEqual(len(result["request"]["quarter_ends"]),8)
            self.assertEqual(result,call("compare","--quarters","8","--as-of",cut))
            self.assertEqual(call("compare","--quarters","8","--mode","public")["answer"]["status"],"abstained")
            markdown=call("compare","--quarters","8","--format","markdown",parse=False)
            self.assertIn("62613 [p. 2]",markdown)
            self.assertIn("40925 [p. 13]",markdown)
            self.assertNotIn("162990",markdown)
            self.assertNotIn("26713",markdown)
            with closing(store.connect(work/"catalogue")) as db:
                self.assertEqual(db.execute("SELECT count(*),count(raw) FROM documents").fetchone()[:],(2,0))
                self.assertEqual(db.execute("SELECT count(*) FROM candidates").fetchone()[0],10)
            print("\nEight-quarter exact-file test: 10/32 verified cells; 22 disclosed gaps.")
