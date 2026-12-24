"""Development evaluator checks. Neural backends and LLM are never mocked as measured."""
import json
import math
import os
from pathlib import Path
import tempfile
import unittest

from nse_research import store
from tools.evaluate_v1 import (load_benchmark, score_rank, evaluate_planner,
                               evaluate, canonical_plan, key, ROOT)
from test_real_pdfs import EXPECTED
from test_v1_retrieval import add


class EvaluationUnitTests(unittest.TestCase):
    def test_reference_labels_match_independent_templates(self):
        b = load_benchmark()
        reference = {}
        for symbol in ("TCS", "INFY"):
            data = json.loads((ROOT / "docs" / "review_templates" / (symbol+"-quarters.json")).read_text())
            for cell in data["cells"]:
                reference[symbol, cell["period_end"], cell["metric"]] = cell["value"]
        self.assertEqual({key(s): s["value"] for s in b["corpus"]}, reference)
        self.assertEqual(len(b["items"]), 28)
        self.assertTrue(all(i["category"] != "adversarial" or i["expected_plan"] is None for i in b["items"]))

    def test_rank_metrics(self):
        a, b, c = ("TCS", "date", "a"), ("INFY", "date", "b"), ("INFY", "date", "c")
        result = score_rank([c, b, a], {a, b})
        self.assertEqual(result["mrr"], .5)
        self.assertEqual(result["recall@1"], 0)
        self.assertEqual(result["recall@3"], 1)
        self.assertAlmostEqual(result["ndcg@3"], (1/math.log2(3)+1/math.log2(4))/(1+1/math.log2(3)))
        self.assertEqual(score_rank([], {a})["mrr"], 0)
        with self.assertRaises(ValueError):
            score_rank([a], set())
        with self.assertRaises(ValueError):
            score_rank([a, a], {a})

    def test_planner_scoring_nonexecute_is_not_unavailable(self):
        b = {"items": [{"id": "x", "question": "unanswerable", "expected_plan": None}]}
        self.assertEqual(evaluate_planner(b, lambda _: {"status": "unavailable"})["exact_matches"], 0)
        self.assertEqual(evaluate_planner(b, lambda _: {"status": "unsupported"})["exact_matches"], 1)

    def test_simulated_confirmation_executes_only_matching_proposal(self):
        p = dict(symbols=["TCS"], periods=["2025-06-30"], operation="facts", metric="revenue_operations")
        actual_source = dict(symbol="TCS", period="2025-06-30", metric="revenue_operations", value="63437")
        item = dict(id="x", question="query", expected_plan=p, mode="observed",
                    expected_spans=[actual_source], expected_status="answered",
                    expected_rows=[dict(actual_source, unit="INR_crore")])
        b = {"items": [item]}
        calls = []
        def confirm(question, proposed, **kwargs):
            calls.append((question, proposed))
            return {"status": "answered", "results": [{
                "status": "answered",
                "rows": [dict(item["expected_rows"][0], sources=[actual_source])]
            }]}
        incorrect = {"tasks": [dict(p, metric="profit_owners")]}
        report = evaluate_planner(b, lambda _: {"status": "planned", "plan": incorrect},
                                  execute_confirmed=confirm)
        self.assertEqual(report["simulated_confirmation"]["end_to_end_matches"], 0)
        self.assertEqual(calls, [])
        proposed = {"tasks": [p]}
        report = evaluate_planner(b, lambda _: {"status": "planned", "plan": proposed},
                                  execute_confirmed=confirm)
        self.assertEqual(report["simulated_confirmation"]["end_to_end_matches"], 1)
        self.assertIs(calls[0][1], proposed)

    def test_peer_order_matters(self):
        p = dict(symbols=["TCS", "INFY"], periods=["2025-06-30"], operation="peer_difference", metric="profit_owners")
        b = {"items": [{"id": "x", "question": "compare", "expected_plan": p}]}
        response = {"status": "planned", "plan": {"tasks": [dict(p, symbols=list(reversed(p["symbols"])))]}}
        self.assertEqual(evaluate_planner(b, lambda _: response)["exact_matches"], 0)
        self.assertEqual(canonical_plan(dict(p, operation="facts")), canonical_plan(dict(p, operation="facts", symbols=list(reversed(p["symbols"])))))


@unittest.skipUnless(all(os.environ.get(x[0]) for x in EXPECTED.values()), "requires authorized exact original PDFs")
class ExactDevelopmentBenchmark(unittest.TestCase):
    def test_actual_sparse_and_gold_plan_tools(self):
        with tempfile.TemporaryDirectory() as d:
            for symbol, (env, sha, _) in EXPECTED.items():
                raw = Path(os.environ[env]).read_bytes()
                self.assertEqual(store.digest(raw), sha)
                add(d, symbol, raw, real=True)
            report = evaluate(d)
            self.assertEqual(report["corpus_size"], 10)
            self.assertEqual(report["question_count"], 28)
            self.assertEqual(report["retrieval_question_count"], 21)
            self.assertEqual(report["no_gold_question_count"], 7)
            self.assertEqual(report["retrieval"]["sparse"]["status"], "measured")
            for config in ("dense", "hybrid", "reranked"):
                self.assertEqual(report["retrieval"][config]["status"], "not_run")
            self.assertEqual(report["planner"]["status"], "not_run")
            self.assertEqual(report["gold_plan_tools"]["count"], 23)
            self.assertEqual(report["gold_plan_tools"]["exact_matches"], 23)
            print("Actual sparse development metrics:", report["retrieval"]["sparse"]["metrics"])
            print("Deterministic gold-plan checks:", report["gold_plan_tools"]["exact_matches"], "/", report["gold_plan_tools"]["count"])
            self.assertEqual(report["status"], "development_only")
