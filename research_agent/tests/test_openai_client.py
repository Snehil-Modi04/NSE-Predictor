import json
import os
import unittest
from unittest.mock import patch

from nse_research.openai_client import OpenAIPlanner, make_planner, api_request, provider_schema
from nse_research.agent import PROPOSAL_SCHEMA, validate_proposal

TASK={"symbols":["TCS"],"periods":["2025-06-30"],"operation":"facts","metric":"revenue_operations"}
QUESTION="TCS revenue for June 2025"

def response(value):
    return {"model":"gpt-6.1-terra","status":"completed","usage":{"input_tokens":23,"output_tokens":17},
            "output":[{"type":"message","status":"completed","content":[{"type":"output_text","text":json.dumps(value)}]}]}

class OpenAITests(unittest.TestCase):
    def setUp(self):
        p=patch.dict(os.environ,{"OPENAI_API_KEY":"fixture-not-real"})
        p.start(); self.addCleanup(p.stop)

    def test_plan_only_and_usage(self):
        requests=[]
        def request(payload,key):
            requests.append(payload)
            return response({"status":"planned","tasks":[TASK]})
        client=OpenAIPlanner(request=request)
        status,plan=validate_proposal(client.plan(QUESTION))
        self.assertEqual(status,"planned")
        self.assertEqual(plan["tasks"],[TASK])
        self.assertEqual(json.loads(requests[0]["input"]),{"question":QUESTION})
        self.assertFalse(requests[0]["store"])
        self.assertEqual(requests[0]["reasoning"]["effort"],"none")
        self.assertEqual(client.provenance["input_tokens"],23)
        self.assertNotIn("fixture-not-real",json.dumps(client.provenance))
        self.assertNotIn("uniqueItems",json.dumps(provider_schema(PROPOSAL_SCHEMA)))
        with self.assertRaises(ValueError):
            client.select(QUESTION,[{"id":"a","text":"private derived evidence"}])
        self.assertEqual(len(requests),1)

    def test_authorized_selector(self):
        client=OpenAIPlanner(allow_cloud_evidence=True,request=lambda p,k:response({"selected":["E1"]}))
        self.assertEqual(client.select(QUESTION,[{"id":"a","text":"authorized"}]),["a"])

    def test_missing_key_and_no_silent_fallback(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}):
            with self.assertRaises(RuntimeError):
                make_planner("gpt-6.1-terra")
        _,selector=make_planner("gpt-6.1-terra")
        self.assertIsNone(selector)

    def test_refusal_incomplete_and_full_schema(self):
        for r in ({"status":"incomplete"},response({"status":"planned","tasks":[{**TASK,"symbols":["TCS","TCS"]}]}),
                  {"model":"gpt-6.1-terra","status":"completed","output":[{"type":"message","status":"completed","content":[{"type":"refusal","refusal":"no"}]}]}):
            with self.subTest(r=r), self.assertRaises(ValueError):
                OpenAIPlanner(request=lambda p,k:r).plan(QUESTION)

    def test_budget_and_transport(self):
        c=OpenAIPlanner(max_calls=1,request=lambda p,k:response({"status":"planned","tasks":[TASK]}))
        c.plan(QUESTION)
        with self.assertRaises(RuntimeError):
            c.plan(QUESTION)
        with patch("nse_research.openai_client.http.client.HTTPSConnection") as factory:
            conn=factory.return_value
            conn.getresponse.return_value.status=429
            with self.assertRaises(RuntimeError):
                api_request({"model":"gpt-6.1-terra"},"fixture")
            factory.assert_called_once_with("api.openai.com",443,timeout=60)
            conn.close.assert_called_once()

if __name__ == "__main__": unittest.main()
