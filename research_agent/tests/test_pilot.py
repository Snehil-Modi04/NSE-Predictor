"""Synthetic documents. No publisher PDFs, real values or benchmark answers."""
from contextlib import closing
from copy import deepcopy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker
from reportlab.pdfgen import canvas

from nse_research import store
from nse_research.__main__ import extract_isolated
from nse_research.parser import ExtractionError, PARSER_VERSION, extract_pdf, number
from nse_research.profiles import PROFILES

EARLY = "2025-07-10T10:00:00+00:00"
REVIEWED = "2025-07-10T11:00:00+00:00"
LATER = "2025-07-10T12:00:00+00:00"
NOW = "2026-01-01T00:00:00.000000+00:00"


def pdf(symbol, *, variant="", revenue=1234, profit=123, profile=None):
    p = profile or PROFILES[symbol]
    b = io.BytesIO()
    c = canvas.Canvas(b, pagesize=(600, 840))
    for page in range(1, max(p.page, p.basis_page or 1)+1):
        if page == p.page:
            c.setFont("Helvetica", 8)
            c.drawCentredString(300, 810, p.issuer.title())
            title = p.table.title()
            c.drawCentredString(300, 794, title if variant != "scope" else "Standalone Results")
            if symbol == "INFY":
                c.drawCentredString(300, 780, "Indian Accounting Standards (Ind AS)")
            c.drawRightString(530, 766, {"unit":"INR lakh","cid_unit":"(cid:12) crore"}.get(variant,"INR crore"))

            def row(y, label, values=(), note=None):
                c.drawString(45, y, label)
                if note:
                    c.drawString(376, y, note)
                for j, value in enumerate(values):
                    c.drawRightString(p.edges[j+1]*600-3, y, str(value))
            for col, h in enumerate(p.headers):
                x = p.edges[col+1]*600-3
                words = h.split()
                split = 3 if symbol=="TCS" else 2
                header = " ".join(words[split:])
                if variant=="contradictory" and col==0:
                    c.drawRightString(x, 762, "year ended" if symbol=="INFY" else "three months ended")
                if variant=="period" and col==0:
                    header=header.replace("2025","2024")
                if symbol=="INFY":
                    c.drawRightString(x, 753, words[0])
                    c.drawRightString(x, 744, words[1])
                    c.drawRightString(x, 735, " ".join(header.split()[:2]))
                    c.drawRightString(x, 726, header.split()[2])
                    c.drawRightString(x, 717, header.split()[-1])
                else:
                    c.drawRightString(x, 749, " ".join(words[:split]))
                    c.drawRightString(x, 736, header)
            count = len(p.headers)
            def vals(x):
                return [f"{x:,}"] + [str(91+j) for j in range(count-1)]
            if variant=="two_amounts":
                row(710, "Revenue from operations", ["12  34"] + vals(revenue)[1:], "11" if symbol=="TCS" else None)
            else:
                row(710, "Revenue from operations", vals(revenue), "11" if symbol=="TCS" else None)
            if variant=="duplicate":
                row(700, "Revenue from operations", vals(888))
            row(687, "Other income", vals(33))
            row(665, "Profit for the period", [str(profit+4)] + [str(182+2*j) for j in range(count-1)])
            row(630, "Total comprehensive income for the period", vals(999))
            row(600, p.parent.title()+":" if variant!="parent" else "Other profit attributable to:")
            row(584, p.owner.title(), vals(profit) if variant!="empty" else ())
            row(569, "Non-controlling interests", vals(5 if variant=="identity" else 4))
            row(539, "Total comprehensive income attributable to:")
            row(524, p.owner.title(), vals(999))
        elif page == p.basis_page and variant != "basis":
            c.drawString(45, 780, "Indian Accounting Standards (Ind AS)")
        else:
            c.drawString(45, 780, "Synthetic fixture")
        c.showPage()
    c.save()
    return b.getvalue()


def attest(doc, raw, extracted, symbol):
    return dict(document_id=doc, sha256=store.digest(raw), reviewer="fixture-reviewer",
                source_url=PROFILES[symbol].url,
                cells=[{k:c[k] for k in store.REVIEW_KEYS} for c in extracted])


class ParserTests(unittest.TestCase):
    def test_both_layouts(self):
        for symbol in PROFILES:
            with self.subTest(symbol=symbol):
                cells = extract_pdf(pdf(symbol), PROFILES[symbol])
                self.assertEqual([c["value"] for c in cells], ["1234", "123"])
                self.assertEqual(cells[1]["parent"], PROFILES[symbol].parent)
                self.assertEqual(cells[0]["page"], PROFILES[symbol].page)
                self.assertEqual(len(cells[0]["bbox"]), 4)

    def test_rejection(self):
        for symbol in PROFILES:
            for variant in ["scope","unit","cid_unit","period","contradictory","two_amounts","duplicate","parent","empty","identity"] + (["basis"] if symbol=="TCS" else []):
                with self.subTest(symbol=symbol, variant=variant):
                    with self.assertRaises(ExtractionError):
                        extract_pdf(pdf(symbol,variant=variant), PROFILES[symbol])

    def test_broken_and_wrong_issuer(self):
        with self.assertRaises(ExtractionError):
            extract_pdf(b"not PDF", PROFILES["TCS"])
        with self.assertRaises(ExtractionError):
            extract_pdf(pdf("INFY"), PROFILES["TCS"])

    def test_number(self):
        for token, value in [("1,23,456","123456"),("(1,234)","-1234"),("0","0")]:
            self.assertEqual(number(token), value)
        for token in ["-", "", "1,2", "4.5", "NaN", "1e3"]:
            with self.assertRaises(ExtractionError):
                number(token)

    def test_worker(self):
        self.assertEqual(extract_isolated(pdf("TCS"), "TCS")[0]["value"], "1234")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = self.dir.name
        self.clock = patch("nse_research.store.now", return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        schema = store.read_json(Path(__file__).resolve().parents[1]/"contracts/research.schema.json")
        self.validator = Draft202012Validator(schema, format_checker=FormatChecker())

    def ingest(self, symbol="TCS", received=EARLY, revenue=1234, retain=False):
        raw = pdf(symbol, revenue=revenue)
        cells = extract_pdf(raw, PROFILES[symbol])
        with patch("nse_research.store.now", return_value=store.clock(received)):
            doc, added = store.import_document(self.root, PROFILES[symbol], raw, cells, parser_version=PARSER_VERSION,
                                                authorization="Synthetic fixture only", retain=retain)
        return raw, cells, doc, added

    def approve(self, raw, extracted, doc, symbol, stamp=REVIEWED):
        with patch("nse_research.store.now", return_value=store.clock(stamp)):
            return store.approve(self.root, raw, attest(doc, raw, extracted, symbol))

    def compare(self, at=LATER, mode="observed"):
        result = store.compare(self.root, as_of=at, mode=mode)
        self.validator.validate(result)
        return result

    def test_ingest_review_compare(self):
        for symbol in PROFILES:
            raw, cells, doc, added = self.ingest(symbol)
            self.assertTrue(added)
            self.approve(raw, cells, doc, symbol)
        result = self.compare()
        self.assertEqual(result["answer"]["status"], "answered")
        self.assertEqual(len(result["facts"]), 4)
        self.assertEqual(len(result["documents"]), 2)
        from nse_research.render import markdown
        rendered = markdown(result)
        self.assertIn("1234 [p. 2]", rendered)
        self.assertIn("#page=13", rendered)
        self.assertEqual(self.compare(mode="public")["answer"]["status"], "abstained")
        self.assertEqual(self.compare(at=EARLY)["answer"]["status"], "abstained")

    def test_dedup_receipt_and_private_bytes(self):
        raw, cells, doc, _ = self.ingest(retain=True)
        same, added = store.import_document(self.root, PROFILES["TCS"], raw, cells, parser_version=PARSER_VERSION,
                                              authorization="Fixture")
        self.assertEqual((same, added), (doc, False))
        with closing(store.connect(self.root)) as db:
            row = db.execute("SELECT received_at,raw FROM documents").fetchone()
            self.assertEqual(row[0], store.clock(EARLY))
            self.assertEqual(row[1], raw)
            self.assertEqual(db.execute("SELECT count(*) FROM candidates").fetchone()[0], 2)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE documents SET received_at='bad'")

    def test_future_invariance_and_partial(self):
        raw, cells, doc, _ = self.ingest("TCS")
        self.approve(raw, cells, doc, "TCS")
        first = self.compare()
        self.assertEqual(first["answer"]["status"], "partial")
        raw, cells, doc, _ = self.ingest("INFY", "2025-07-11T10:00:00Z")
        self.approve(raw, cells, doc, "INFY", "2025-07-11T11:00:00Z")
        self.assertEqual(first, self.compare())
        self.assertEqual(self.compare(at="2025-07-11T11:00:00Z")["answer"]["status"], "answered")

    def test_mismatched_review(self):
        raw, cells, doc, _ = self.ingest()
        attestation = attest(doc, raw, cells, "TCS")
        bad = deepcopy(attestation)
        bad["cells"][0]["value"]="999"
        with self.assertRaises(ValueError):
            store.approve(self.root, raw, bad)
        with self.assertRaises(ValueError):
            store.approve(self.root, b"different", attestation)
        self.assertEqual(self.compare()["answer"]["status"], "abstained")

    def test_conflict_and_revocation(self):
        raw, cells, doc, _ = self.ingest()
        self.approve(raw, cells, doc, "TCS")
        raw, cells, other, _ = self.ingest(revenue=999)
        self.approve(raw, cells, other, "TCS")
        result = self.compare()
        self.assertIn("conflict", {g["reason"] for g in result["answer"]["gaps"]})
        store.revoke(self.root, other)
        self.assertNotIn("conflict", {g["reason"] for g in self.compare()["answer"]["gaps"]})

    def test_write_guard_and_no_raw_default(self):
        self.ingest()
        with closing(store.connect(self.root, write=True)) as db, db:
            self.assertIsNone(db.execute("SELECT raw FROM documents").fetchone()[0])
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM documents")

    def test_predictor_path_denied(self):
        with self.assertRaises(ValueError):
            store.connect(Path(__file__).resolve().parents[1]/"should-not-exist",write=True)

    def test_candidate_validation(self):
        raw = pdf("TCS")
        cells = extract_pdf(raw, PROFILES["TCS"])
        cells[0]["column"] = "quarter ended march 31 2025"
        with self.assertRaises(ValueError):
            store.import_document(self.root, PROFILES["TCS"], raw, cells, parser_version=PARSER_VERSION,
                                  authorization="Fixture")

    def test_integrity_guards(self):
        self.ingest()
        with closing(store.connect(self.root, write=True)) as db, db:
            db.execute("DROP TRIGGER documents_delete")
        with self.assertRaises(ValueError):
            store.connect(self.root)

    def test_permissions(self):
        self.ingest()
        Path(self.root, "research.sqlite3").chmod(0o644)
        with self.assertRaises(ValueError):
            store.connect(self.root)

    def test_timezone(self):
        self.assertEqual(store.clock(EARLY), store.clock("2025-07-10T15:30:00+05:30"))
        with self.assertRaises(ValueError):
            store.clock("2025-07-10T10:00:00")


if __name__ == "__main__":
    unittest.main()
