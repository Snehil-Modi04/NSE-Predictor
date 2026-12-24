import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import v1_doctor as doctor


class DoctorTests(unittest.TestCase):
    def test_pdf_identity_and_redaction(self):
        raw = b"%PDF-private-contents"
        with patch("nse_research.__main__.read_pdf", return_value=raw) as reader, patch(
                "tools.v1_demo.EXACT", {"TCS": hashlib.sha256(raw).hexdigest()}):
            good = doctor.check_pdf("/private/authorized.pdf", "TCS")
            self.assertEqual(good["status"], "ok")
            reader.assert_called_once_with("/private/authorized.pdf")
        with patch("nse_research.__main__.read_pdf", return_value=raw):
            mismatch = doctor.check_pdf("/private/authorized.pdf", "TCS")
            self.assertEqual(mismatch["code"], "pdf_hash_mismatch")
        with patch("nse_research.__main__.read_pdf", side_effect=OSError("/private/authorized.pdf")):
            invalid = doctor.check_pdf("/private/authorized.pdf", "TCS")
            self.assertEqual(invalid["code"], "pdf_unreadable")
        self.assertEqual(doctor.check_pdf(None, "TCS")["code"], "pdf_path_missing")
        report = json.dumps([good, mismatch, invalid])
        self.assertNotIn("/private/", report)
        self.assertNotIn("private-contents", report)

    def test_snapshot_fingerprint_and_invalid_path(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.assertEqual(doctor.check_snapshot(path, True)["code"], "snapshot_invalid")
            (path / "config.json").write_text("{}")
            (path / "model.safetensors").write_bytes(b"test stub")
            first = doctor.check_snapshot(path, True)
            self.assertEqual(first["status"], "ok")
            (path / "model.safetensors").write_bytes(b"changed stub")
            self.assertNotEqual(first["sha256"], doctor.check_snapshot(path, True)["sha256"])
            self.assertNotIn(str(path), json.dumps(first))
        self.assertEqual(doctor.check_snapshot(None, False)["status"], "not_run")
        self.assertEqual(doctor.check_snapshot(None, True)["code"], "snapshot_path_missing")

    def test_local_model_raw_smoke(self):
        model = "qwen2.5:7b"
        calls = []
        def request(route, payload=None, *, timeout):
            calls.append((route, payload, timeout))
            if route == "/api/tags":
                return {"models": [{"name": model, "digest": "a" * 64}]}
            if route == "/api/version":
                return {"version": "0.17.2"}
            if route == "/api/chat":
                return {"model": model, "done": True, "message": {"content": json.dumps(
                    {"status": "planned", **doctor.EXPECTED_PLAN})}}
            raise AssertionError("Disallowed route")
        with patch("nse_research.ollama_client.local_request", side_effect=request):
            connection, result = doctor.check_ollama(model, smoke=True, offline=False)
        self.assertEqual(connection["status"], "ok")
        self.assertEqual(result["status"], "ok")
        chat = [c for c in calls if c[0] == "/api/chat"]
        self.assertEqual(len(chat), 1)
        payload = chat[0][1]
        self.assertEqual(json.loads(payload["messages"][1]["content"]),
                         {"question": doctor.QUESTION})
        self.assertNotIn("passages", json.dumps(payload))
        self.assertEqual(chat[0][2], 75)

    def test_declined_and_mismatched_model_not_success(self):
        model = "qwen2.5:7b"
        for response, code in [
            ({"status": "clarify", "tasks": []}, "model_declined_supported_question"),
            ({"status": "planned", "tasks": [{**doctor.EXPECTED_PLAN["tasks"][0],
                                             "metric": "profit_owners"}]}, "model_plan_mismatch"),
        ]:
            with self.subTest(code=code):
                with patch("nse_research.ollama_client.OllamaPlanner") as cls:
                    planner = cls.return_value
                    planner.provenance = {"digest": "b" * 64, "runtime": "1.0.0"}
                    planner.plan.return_value = response
                    connection, smoke = doctor.check_ollama(model, smoke=True, offline=False)
                self.assertEqual(connection["status"], "ok")
                self.assertEqual(smoke["code"], code)

    def test_no_network_in_offline_mode(self):
        with patch("nse_research.ollama_client.local_request") as request:
            connection, smoke = doctor.check_ollama("qwen2.5:7b", smoke=True, offline=True)
            request.assert_not_called()
        self.assertEqual(connection["status"], "not_run")
        self.assertEqual(smoke["status"], "ok")
        self.assertIn("no model inference", smoke["result"])

    def test_local_model_error_redacts_exception_and_invalid_metadata(self):
        with patch("nse_research.ollama_client.local_request", side_effect=OSError("/private/path")):
            conn, smoke = doctor.check_ollama("qwen2.5:7b", smoke=True, offline=False)
            self.assertEqual(conn["status"], "error")
            self.assertEqual(smoke["status"], "not_run")
            self.assertNotIn("/private/path", json.dumps(conn))
        with patch("nse_research.ollama_client.OllamaPlanner") as cls:
            cls.return_value.provenance = {"digest": "/private/path", "runtime": "1.0.0"}
            conn, _ = doctor.check_ollama("qwen2.5:7b", smoke=True, offline=False)
            self.assertEqual(conn["status"], "error")
            self.assertNotIn("/private/path", json.dumps(conn))

    def test_neural_smoke_uses_synthetic_passages_and_detects_failure(self):
        snapshots = {"embedding": {"status": "ok"}, "reranker": {"status": "ok"}}
        calls = []
        def rank(query, passages):
            calls.append((query, [p.id for p in passages]))
            return [(p.id, 1.0) for p in passages]
        with patch.dict(os.environ, {}, clear=False), patch(
                "nse_research.local_models.LocalDense") as dense, patch(
                "nse_research.local_models.LocalReranker") as reranker:
            dense.return_value.rank.side_effect = rank
            reranker.return_value.rank.side_effect = rank
            result = doctor.check_neural("embedding", "reranker", "reranked", snapshots, True)
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
            self.assertEqual(os.environ["TRANSFORMERS_OFFLINE"], "1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["ranked_count"], 2)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(ids == ["synthetic-0", "synthetic-1"] for _, ids in calls))
        with patch.dict(os.environ, {}, clear=False), patch("nse_research.local_models.LocalDense") as dense:
            dense.return_value.rank.return_value = [("invented", 1.0)]
            result = doctor.check_neural("embedding", None, "dense", snapshots, True)
            self.assertEqual(result["code"], "local_neural_smoke_failed")

    def test_cli_failed_exit_and_env_defaults(self):
        env = {"NSE_RESEARCH_TCS_PDF": "/private/TCS.pdf", "NSE_RESEARCH_INFY_PDF": "/private/INFY.pdf",
               "EMBEDDING_MODEL": "/private/embedding", "RERANKER_MODEL": "/private/reranker"}
        with patch.dict(os.environ, env, clear=True), patch("tools.v1_doctor.diagnose",
                                                         return_value={"status": "failed"}) as diagnose:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = doctor.main(["--smoke", "--ollama-model", "qwen2.5:3b"])
        self.assertEqual(code, 1)
        args = diagnose.call_args.args[0]
        self.assertEqual(args.tcs_pdf, env["NSE_RESEARCH_TCS_PDF"])
        self.assertEqual(args.embedding_model, env["EMBEDDING_MODEL"])
        self.assertEqual(args.ollama_model, "qwen2.5:3b")
        self.assertTrue(args.smoke)
        self.assertEqual(json.loads(out.getvalue()), {"status": "failed"})

    def test_package_failure_does_not_mislabel_optional_groups(self):
        from importlib.metadata import PackageNotFoundError
        with patch("tools.v1_doctor.metadata.version", side_effect=PackageNotFoundError):
            groups = doctor.check_packages("sparse")
        self.assertEqual(groups["core"]["status"], "error")
        self.assertEqual(groups["web"]["status"], "error")
        self.assertEqual(groups["ml"]["status"], "optional_missing")
        self.assertEqual(groups["test"]["status"], "optional_missing")


if __name__ == "__main__":
    unittest.main()
