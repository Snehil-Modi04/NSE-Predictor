"""Offline browser adapter tests; no LLM network calls or real data."""
import re
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from nse_research.v1_web import create_app, MAX_BODY, PLAN_TTL

HOST = "http://127.0.0.1:8765"
QUESTION = "Compare TCS and Infosys revenue for June 2025."
PLAN = {"tasks": [{
    "symbols": ["TCS", "INFY"], "periods": ["2025-06-30"],
    "operation": "peer_difference", "metric": "revenue_operations"
}]}


class FakeAgent:
    def __init__(self):
        self.executions = []
        self.proposals = []
        self.selection_options = []

    def propose(self, question):
        self.proposals.append(question)
        return {"status": "planned", "plan": PLAN, "message": "Review the plan",
                "trace": {"private_test_marker": "must not leave service"}}

    def execute_confirmed(self, question, plan, *, mode, as_of, select_evidence=True):
        self.executions.append((question, plan, mode, as_of))
        self.selection_options.append(select_evidence)
        return {"status": "answered", "mode": mode, "as_of": as_of, "results": [],
                "retrieval": [], "highlights": [], "trace": {"private_test_marker": "hidden",
                "retrieval_failed": True, "selection_status": "unavailable"}}


class WebTest(unittest.TestCase):
    def setUp(self):
        self.agent = FakeAgent()
        self.clock = 100
        self.app = create_app(self.agent, clock=lambda: self.clock)
        self.client = TestClient(self.app, base_url=HOST, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)

    def propose(self, **kwargs):
        return self.client.post("/api/plan", json={"question": QUESTION, **kwargs})

    def test_scope_and_confirmation(self):
        response = self.propose(mode="public", as_of="2025-07-01T12:30:00+05:30")
        self.assertEqual(response.status_code, 200)
        proposal = response.json()
        self.assertEqual(proposal["as_of"], "2025-07-01T07:00:00+00:00")
        self.assertEqual(proposal["plan"], PLAN)
        self.assertNotIn("trace", proposal)
        self.assertNotIn("private_test_marker", response.text)
        ident = proposal["proposal_id"]
        for invalid in (
            {"proposal_id": ident, "confirmed": False},
            {"proposal_id": ident, "confirmed": 1},
            {"proposal_id": ident, "confirmed": "true"},
            {"proposal_id": ident},
            {"proposal_id": ident, "confirmed": True, "plan": {"tasks": []}},
            {"proposal_id": ident, "confirmed": True, "question": "replacement"},
        ):
            self.assertEqual(self.client.post("/api/execute", json=invalid).status_code, 422)
        self.assertFalse(self.agent.executions)
        result = self.client.post("/api/execute", json={"proposal_id": ident, "confirmed": True})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.agent.executions, [(QUESTION, PLAN, "public", proposal["as_of"])])
        self.assertNotIn("trace", result.json())
        self.assertEqual(result.json()["execution"], {"retrieval_failed": True, "selection_status": "unavailable"})
        self.assertNotIn("private_test_marker", result.text)
        reused = self.client.post("/api/execute", json={"proposal_id": ident, "confirmed": True})
        self.assertEqual(reused.status_code, 409)
        self.assertEqual(len(self.agent.executions), 1)

    def test_expired_and_unknown_proposal(self):
        ident = self.propose().json()["proposal_id"]
        self.clock += PLAN_TTL
        for token in (ident, "a" * 32):
            response = self.client.post("/api/execute", json={"proposal_id": token, "confirmed": True})
            self.assertEqual(response.status_code, 409)
        self.assertFalse(self.agent.executions)

    def test_validation_and_bounded_body(self):
        self.assertEqual(self.propose(question=" ").status_code, 422)
        self.assertEqual(self.propose(question="x" * 1001).status_code, 422)
        self.assertEqual(self.propose(as_of="2025-06-30T12:00:00").status_code, 422)
        self.assertEqual(self.propose(as_of="2099-06-30T12:00:00Z").status_code, 422)
        self.assertEqual(self.propose(method="reranked").status_code, 422)
        response = self.client.post("/api/plan", content="x" * (MAX_BODY + 1),
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 413)
        response = self.client.post("/api/plan",
                                    content='{"question":"first","question":"second"}',
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/plan", data={"question": "q"})
        self.assertEqual(response.status_code, 415)
        self.assertFalse(self.agent.proposals)

    def test_host_origin_and_network_boundary(self):
        for headers in (
            {"Host": "evil.example"},
            {"Host": "localhost"},
            {"Origin": "http://evil.example"},
            {"Origin": "null"},
            {"Origin": "http://127.0.0.1:5000"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Sec-Fetch-Site": "same-site"},
        ):
            response = self.client.post("/api/plan", headers=headers, json={"question": QUESTION})
            self.assertEqual(response.status_code, 403, headers)
            self.assertEqual(response.headers["cache-control"], "no-store")
        with TestClient(self.app, base_url=HOST, client=("192.168.1.3", 50000)) as remote:
            self.assertEqual(remote.get("/").status_code, 403)
        self.assertFalse(self.agent.proposals)
        same = self.client.post("/api/plan", headers={"Origin": HOST, "Sec-Fetch-Site": "same-origin"},
                                json={"question": QUESTION})
        self.assertEqual(same.status_code, 200)

    def test_static_shell_and_csp(self):
        page = self.client.get("/", headers={"Sec-Fetch-Site": "same-site"})
        self.assertEqual(page.status_code, 200)
        self.assertIn("NSE Intelligence Desk", page.text)
        self.assertNotIn("__CSP_NONCE__", page.text)
        nonce = re.search(r'<script nonce="([^"]+)">', page.text).group(1)
        self.assertIn(f"script-src 'nonce-{nonce}'", page.headers["content-security-policy"])
        self.assertIn("frame-ancestors 'none'", page.headers["content-security-policy"])
        self.assertNotIn("innerHTML", page.text)
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/api/status").json()["local_only"], True)

    def test_single_inference_concurrency(self):
        began, release = threading.Event(), threading.Event()
        original = self.agent.propose

        def slow(question):
            began.set()
            release.wait(3)
            return original(question)

        self.agent.propose = slow
        with ThreadPoolExecutor(max_workers=1) as executor:
            first = executor.submit(self.propose)
            self.assertTrue(began.wait(2))
            try:
                with TestClient(self.app, base_url=HOST, client=("127.0.0.1", 50001)) as other:
                    second = other.post("/api/plan", json={"question": QUESTION})
                    self.assertEqual(second.status_code, 429)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3).status_code, 200)
        self.assertEqual(len(self.agent.proposals), 1)

    def test_unavailable_agent_error_is_private(self):
        def failed(_):
            raise RuntimeError("private /path and prompt")
        self.agent.propose = failed
        response = self.propose()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("/path", response.text)
        self.assertNotIn("prompt", response.text)

    def test_plan_unavailable_not_confirmable(self):
        self.agent.propose = lambda _: {"status": "unsupported", "plan": None, "message": "Unsupported", "trace": {"hidden": 1}}
        data = self.propose().json()
        self.assertIsNone(data["proposal_id"])
        self.assertIsNone(data["plan"])
        self.assertNotIn("trace", data)

    def test_public_planning_metadata_is_allowlisted_and_bound_to_execution(self):
        trace = {"planning_source": "offline_fallback", "fallback_reason": "scope_mismatch",
                 "private_prompt": "private-model-reasoning"}
        self.agent.propose = lambda _: {"status": "planned", "plan": PLAN, "message": "Review", "trace": trace}
        proposal = self.propose().json()
        expected = {"planning_source": "offline_fallback", "fallback_reason": "scope_mismatch"}
        self.assertEqual(proposal["planning"], expected)
        self.assertNotIn("private-model-reasoning", str(proposal))
        # Execution shows only the server-retained proposal metadata, not later mutations.
        trace["planning_source"] = "model"
        result = self.client.post("/api/execute", json={"proposal_id": proposal["proposal_id"], "confirmed": True})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["planning"], expected)
        self.assertEqual(self.agent.selection_options, [False])
        self.assertNotIn("private_test_marker", result.text)

    def test_unknown_or_inconsistent_planning_metadata_is_not_exposed(self):
        for trace, expected in (
            ({"planning_source": "model", "fallback_reason": "scope_mismatch"}, {"planning_source": "model"}),
            ({"planning_source": "offline_fallback", "fallback_reason": "private path"}, {"planning_source": "offline_fallback"}),
            ({"planning_source": ["model"], "fallback_reason": None}, None),
            ({"planning_source": "private model prompt"}, None),
        ):
            self.agent.propose = lambda _: {"status": "clarify", "plan": None, "message": "Clarify", "trace": trace}
            data = self.propose().json()
            self.assertEqual(data.get("planning"), expected)
            self.assertIsNone(data["proposal_id"])
            self.assertNotIn("trace", data)

    def test_public_only_question_requires_public_mode(self):
        question = "TCS June 2025 revenue from operations using public-availability evidence only."
        response = self.propose(question=question, mode="observed")
        self.assertEqual(response.status_code, 422)
        self.assertIn("public availability mode", response.json()["error"])
        self.assertFalse(self.agent.proposals)
        self.assertEqual(self.propose(question=question, mode="public").status_code, 200)

    def test_status_provenance_is_allowlisted(self):
        from types import SimpleNamespace
        self.agent.planner = SimpleNamespace(provenance={"provider": "private-model-id", "cloud_evidence": "private-token"})
        data = self.client.get("/api/status").json()
        self.assertEqual(data["llm_provider"], "unknown")
        self.assertIs(data["cloud_evidence"], False)
        self.agent.planner.provenance = {"provider": "openai", "cloud_evidence": True, "api_key": "secret"}
        data = self.client.get("/api/status").json()
        self.assertEqual(data["llm_provider"], "openai")
        self.assertIs(data["cloud_evidence"], True)
        self.assertIs(data["local_recovery"], False)
        self.assertNotIn("api_key", data)


if __name__ == "__main__":
    unittest.main()
