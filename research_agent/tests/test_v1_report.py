"""Tests for saved-result reporting; inputs are synthetic unless noted."""
from pathlib import Path
import tempfile
import unittest

from tools.v1_report import load_report, render, pct

ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    def test_real_offline_checkpoint_no_model_attribution(self):
        report = load_report(ROOT / "docs/v1-offline-results.json")
        result = render(report)
        self.assertIn("28/28 (100.00%)", result)
        self.assertIn("23/23 (100.00%)", result)
        self.assertIn("95.24%", result)
        self.assertIn("unrecorded: 28", result)
        self.assertIn("not_run", result)
        self.assertIn("not held-out generalization", result)
        self.assertNotIn("Model-source exact dispositions", result)

    def test_provenance_and_fallback_both_visible(self):
        result = render({
            "benchmark": "v1-dev-1", "retrieval": {}, "planner": {
                "status": "measured", "count": 5, "exact_matches": 3,
                "per_question": [
                    {"status": "planned", "match": True, "planning_source": "model"},
                    {"status": "clarify", "match": False, "planning_source": "model",
                     "fallback_reason": "provider_declined"},
                    {"status": "planned", "match": True, "planning_source": "offline_fallback",
                     "fallback_reason": "invalid_plan"},
                    {"status": "clarify", "match": True},
                    {"status": "unavailable", "match": False, "fallback_reason": "provider_unavailable"},
                ],
            },
        })
        self.assertIn("3/5 (60.00%)", result)
        self.assertIn("offline_fallback: 1", result)
        self.assertIn("Fallback reasons: invalid_plan: 1", result)
        self.assertIn("provider_declined: 1", result)
        self.assertIn("provider_unavailable: 1", result)
        self.assertIn("Model-source exact dispositions: 1/2 (50.00%)", result)
        self.assertIn("not an all-question LLM accuracy", result)
        self.assertIn("Fallback-assisted results", result)

    def test_answer_rates_missing_are_not_zero(self):
        result = render({
            "benchmark": "v1-dev-1", "question_count": 1, "full_question_count": 28,
            "subset": "prespecified_prefix", "arms": {
                "llm_only": {"status": "measured", "count": 1, "counts": {"returned_payload": 1},
                             "rates": {"citation_precision": None, "status_accuracy": 0.5,
                                       "exact_answer_accuracy": 0, "fully_grounded_accuracy": 0}},
                "dense": {"status": "error", "count": 1, "counts": {"returned_payload": 0},
                          "rates": {"exact_answer_accuracy": 0}},
                "hybrid": {"status": "not_run", "reason": "No configured model"},
            },
        })
        self.assertIn("Prefix-limited run", result)
        self.assertIn("| dense | error | 0/1 (0.00%) | — | — | — |", result)
        self.assertIn("| hybrid | not_run | — |", result)
        self.assertIn("| llm_only | measured | 1/1 (100.00%) | — | 50.00% | 0.00% |", result)
        self.assertIn("Null or undefined denominators", result)

    def test_invalid_report_and_nonfinite_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text('{"benchmark":"v1-dev-1","status":"development_only","arms":{},"x":NaN}')
            with self.assertRaises(ValueError):
                load_report(path)
            path.write_text('{"benchmark":"invalid","status":"development_only","arms":{}}')
            with self.assertRaises(ValueError):
                load_report(path)
        for value in (True, None, "0.5", -1, 1.5, float("inf"), float("nan")):
            self.assertEqual(pct(value), "—")


if __name__ == "__main__":
    unittest.main()
