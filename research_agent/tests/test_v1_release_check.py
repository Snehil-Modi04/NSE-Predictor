import json
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace

from tools.v1_release_check import REQUIRED, run

class ReleaseCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.env = {k:"fixture" for k in REQUIRED}
        self.env["OPENAI_API_KEY"]="must-not-inherit"
        self.calls=[]

    def runner(self, responses):
        def invoke(args, *, env, stdout, stderr, check):
            self.calls.append(args)
            self.assertNotIn("OPENAI_API_KEY",env)
            self.assertEqual(env["HF_HUB_OFFLINE"],"1")
            self.assertEqual(env["TRANSFORMERS_OFFLINE"],"1")
            self.assertEqual(env["OLLAMA_HOST"],"127.0.0.1:11434")
            payload, rc = responses.pop(0)
            stdout.write(json.dumps(payload))
            return SimpleNamespace(returncode=rc)
        return invoke

    def test_diagnostics_gate(self):
        r=run(self.path,"qwen2.5:7b",env=self.env,
              runner=self.runner([({"status":"failed"},1)]))
        self.assertEqual(r["status"],"blocked_by_diagnostics")
        self.assertEqual(len(self.calls),1)
        self.assertTrue((self.path/"doctor.json").is_file())

    def test_no_fake_success_when_unmeasured(self):
        r=run(self.path,"qwen2.5:7b",env=self.env,
              runner=self.runner([({"status":"smoke_passed"},0),
                                  ({"retrieval":{"sparse":{"status":"measured"}}},0)]))
        self.assertEqual(r["status"],"incomplete_measurements")
        self.assertEqual(len(self.calls),2)

    def test_model_decline_is_measured_not_discarded(self):
        d={"status":"failed","checks":{"planning_smoke":{"status":"error","code":"model_declined_supported_question"},
            "ollama":{"status":"ok"},"neural_smoke":{"status":"ok"},
            "packages":{"core":{"status":"ok"}},"pdfs":{"TCS":{"status":"ok"}},
            "snapshots":{"embedding":{"status":"ok"}}}}
        e={"retrieval":{a:{"status":"measured"} for a in ("sparse","dense","hybrid","reranked")},
            "planner":{"status":"measured"}}
        r=run(self.path,"qwen2.5:7b",env=self.env,runner=self.runner([(d,1),(e,0)]))
        self.assertEqual(r["status"],"measurements_collected")
        self.assertTrue(r["stages"][0]["planning_quality_smoke_failed"])

    def test_full_workflow_and_prefix_label(self):
        from tools.evaluate_v1_answers import ARMS
        eval_result={"retrieval":{a:{"status":"measured"} for a in ("sparse","dense","hybrid","reranked")},
                     "planner":{"status":"measured"}}
        r=run(self.path,"qwen2.5:7b",env=self.env,answers=True,answer_limit=3,
              runner=self.runner([({"status":"smoke_passed"},0),(eval_result,0),
                                  ({"arms":{a:{"status":"measured"} for a in ARMS}},0)]))
        self.assertEqual(r["status"],"measurements_collected")
        self.assertEqual(r["answer_comparison"],"prefix")
        self.assertEqual(self.calls[-1][-2:],["--limit","3"])

if __name__=="__main__":
    unittest.main()
