"""Isolated answer evaluator tests; fake LLM outputs are never measured claims."""
import os
from pathlib import Path
import tempfile
import unittest

from nse_research import store
from nse_research.retrieval import Chunk
from tools.evaluate_v1 import load_benchmark
from tools.evaluate_v1_answers import (ANSWER_SCHEMA, SYSTEM, score_answer,
                                       one_arm, evaluate_answers)
from test_real_pdfs import EXPECTED
from test_v1_retrieval import add


class AnswerScoringTests(unittest.TestCase):
    def setUp(self):
        self.benchmark = load_benchmark()
        self.item = self.benchmark["items"][0]
        self.expected = self.item["expected_rows"][0]
        self.source = ("TCS", "2025-06-30", "revenue_operations")

    def answer(self, citations, value="63437"):
        return {"status": "answered", "rows": [dict(self.expected, citations=citations, value=value)]}

    def test_exact_amount_without_evidence_is_not_grounded(self):
        result = score_answer(self.item, self.answer([]), {})
        self.assertTrue(result["exact_rows"])
        self.assertEqual(result["numeric_correct"], 1)
        self.assertFalse(result["fully_grounded"])
        self.assertEqual(result["unsupported_numeric_claims"], 1)
        self.assertEqual(result["citation_recalled"], 0)

    def test_citation_must_be_retrieved_relevant_and_support_correct_value(self):
        known = {"E1": self.source}
        valid = score_answer(self.item, self.answer(["E1"]), known)
        self.assertTrue(valid["fully_grounded"])
        self.assertEqual(valid["citation_valid"], 1)
        self.assertEqual(valid["citation_recalled"], 1)
        unavailable = score_answer(self.item, self.answer(["E2"]), known)
        self.assertFalse(unavailable["fully_grounded"])
        self.assertEqual(unavailable["invalid_citation_links"], 1)
        wrong_amount = score_answer(self.item, self.answer(["E1"], "63438"), known)
        self.assertFalse(wrong_amount["fully_grounded"])
        self.assertEqual(wrong_amount["numeric_correct"], 0)
        self.assertEqual(wrong_amount["invalid_citation_links"], 1)

    def test_missing_row_not_equal_to_omitted_row(self):
        item = next(i for i in self.benchmark["items"] if i["expected_status"] == "abstained")
        answer = {"status": "abstained", "rows": []}
        self.assertFalse(score_answer(item, answer, {})["exact_rows"])
        answer["rows"] = [dict(item["expected_rows"][0], citations=[])]
        self.assertTrue(score_answer(item, answer, {})["fully_grounded"])

    def test_shared_prompt_and_no_gold_in_context(self):
        p = Chunk("approved", "TCS", "revenue_operations", "2025-06-30",
                  "approved evidence content", "cell", "doc", "source", 2, "sha")
        calls = []
        class Client:
            def _chat(_, system, content, schema):
                calls.append((system, content, schema))
                return {"status": "answered", "rows": [dict(self.expected,
                    citations=["E1"] if content["passages"] else [])]}
        class Dense:
            def rank(_, question, passages):
                return [(passage.id, 1.0) for passage in passages]
        llm = one_arm(self.benchmark, [p], "llm_only", Client(), limit=1)
        dense = one_arm(self.benchmark, [p], "dense", Client(), limit=1, dense=Dense())
        self.assertEqual(calls[0][0], SYSTEM)
        self.assertEqual(calls[0][2], ANSWER_SCHEMA)
        self.assertEqual(calls[0][0], calls[1][0])
        self.assertEqual(calls[0][2], calls[1][2])
        self.assertEqual(calls[0][1], {"question":self.item["question"],
                                       "availability_mode":"observed", "passages":[]})
        self.assertEqual(calls[1][1]["passages"], [{"id":"E1","text":"approved evidence content"}])
        self.assertEqual(set(calls[1][1]), {"question","availability_mode","passages"})
        self.assertEqual(llm["rates"]["exact_answer_accuracy"], 1)
        self.assertEqual(llm["rates"]["fully_grounded_accuracy"], 0)
        self.assertEqual(dense["rates"]["fully_grounded_accuracy"], 1)
        self.assertNotIn("value", dense["per_question"][0])  # generated values discarded

    def test_schema_rejects_duplicates_and_unstructured_payload(self):
        self.assertFalse(score_answer(self.item, {"status":"answered","rows":[],
                                                  "advice":"untrusted"}, {})["valid_response"])
        duplicate = self.answer(["E1"])
        duplicate["rows"].append(duplicate["rows"][0])
        self.assertFalse(score_answer(self.item, duplicate, {"E1": self.source})["valid_response"])


@unittest.skipUnless(all(os.environ.get(x[0]) for x in EXPECTED.values()), "requires authorized exact original PDFs")
class AnswerEvaluationIntegration(unittest.TestCase):
    def test_no_model_is_not_run_with_frozen_real_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            for symbol, (env, sha, _) in EXPECTED.items():
                raw = Path(os.environ[env]).read_bytes()
                self.assertEqual(store.digest(raw), sha)
                add(d, symbol, raw, real=True)
            report = evaluate_answers(d, limit=3)
            self.assertEqual(report["question_count"], 3)
            self.assertEqual(report["subset"], "prespecified_prefix")
            self.assertEqual(report["full_question_count"], 28)
            for arm in report["arms"].values():
                self.assertEqual(arm["status"], "not_run")
            with self.assertRaises(ValueError):
                evaluate_answers(d, limit=0)
