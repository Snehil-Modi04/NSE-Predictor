"""Local-only preflight and optional synthetic inference smoke test.

Reads exact PDF bytes for hash checks only. No document text is extracted,
catalogue writes are made, provider credentials are read, or cloud endpoints
are contacted. The optional Ollama planning smoke uses a fixed question and
no source facts; the neural smoke ranks synthetic non-financial passages.
"""
import argparse
import contextlib
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
MODEL_TAGS = ("qwen2.5:7b", "qwen2.5:3b")
QUESTION = "What was the revenue of TCS in June 2025?"
EXPECTED_PLAN = {"tasks": [{"symbols": ["TCS"], "periods": ["2025-06-30"],
                            "operation": "facts", "metric": "revenue_operations"}]}
MODEL_HINT = ("Use an existing trusted local snapshot directory, not a repository ID. "
              "Set EMBEDDING_MODEL/RERANKER_MODEL or pass --embedding-model/--reranker-model.")


def _record(status, **fields):
    return {"status": status, **fields}


def _error(code, exc=None, **fields):
    # Raw exceptions may contain user paths, document details or server payloads.
    return _record("error", code=code,
                   **({"error_type": type(exc).__name__} if exc is not None else {}),
                   **fields)


def check_packages(method):
    groups = {"core": "requirements.txt", "web": "requirements-v1-web.txt",
              "ml": "requirements-v1-ml.txt", "test": "requirements-dev.txt"}
    from nse_research.local_models import dense_backend
    selected_backend = dense_backend()
    result = {}
    for group, filename in groups.items():
        required = group in ("core", "web") or (group == "ml" and method != "sparse")
        packages = {}
        for line in (ROOT / filename).read_text().splitlines():
            if not line.strip() or line.lstrip().startswith(("#", "-r")):
                continue
            name, pin = line.strip().split("==", 1)
            name = name.split("[", 1)[0]
            try:
                installed = metadata.version(name)
            except metadata.PackageNotFoundError:
                installed = None
            packages[name] = {"installed": installed, "expected": pin,
                              "matches": installed == pin,
                              "required_for_backend": name != "faiss-cpu" or selected_backend=="faiss"}
        if group == "ml":
            # Torch is an indirect dependency, not a project-pinned version.
            try:
                torch_version = metadata.version("torch")
            except metadata.PackageNotFoundError:
                torch_version = None
            packages["torch"] = {"installed": torch_version, "expected": None,
                                 "matches": torch_version is not None}
        ok = all(p["matches"] for p in packages.values() if p.get("required_for_backend",True))
        result[group] = _record("ok" if ok else ("error" if required else "optional_missing"),
                                required=required, packages=packages,
                                **({} if ok else {"hint": f"python -m pip install -r {filename}"}))
    return result


def check_pdf(path, symbol):
    if not path:
        return _error("pdf_path_missing", hint=f"Set NSE_RESEARCH_{symbol}_PDF or --{symbol.lower()}-pdf.")
    try:
        # Import lazily so missing core packages still produce a diagnostic.
        from nse_research.__main__ import read_pdf
        from tools.v1_demo import EXACT
        digest = hashlib.sha256(read_pdf(path)).hexdigest()
        if digest != EXACT[symbol]:
            return _error("pdf_hash_mismatch", hint="Use the original independently reviewed PDF version.")
        return _record("ok", sha256=digest)
    except Exception as exc:
        return _error("pdf_unreadable", exc, hint="Check the original PDF path and core dependencies.")


def check_snapshot(path, required):
    if not path:
        if required:
            return _error("snapshot_path_missing", hint=MODEL_HINT)
        return _record("not_run", reason="Snapshot not required for selected method.")
    try:
        from nse_research.local_models import fingerprint
        _, digest = fingerprint(path)
        return _record("ok", sha256=digest)
    except Exception as exc:
        return _error("snapshot_invalid", exc, hint=MODEL_HINT)


def _safe_local_provenance(provenance):
    # Local server metadata is untrusted; only permit bounded version/digest fields.
    digest = provenance.get("digest")
    runtime = provenance.get("runtime")
    if not isinstance(digest, str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", digest):
        raise ValueError("Unexpected local model digest")
    if not isinstance(runtime, str) or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,63}", runtime):
        raise ValueError("Unexpected local runtime version")
    return {"digest": digest, "runtime": runtime}


def check_ollama(model, *, smoke, offline):
    if offline:
        skip = _record("not_run", reason="Explicit offline rule planner selected.")
        if not smoke:
            return skip, skip
        try:
            from nse_research.offline import OfflinePlanner
            from nse_research.agent import validate_proposal
            status, plan = validate_proposal(OfflinePlanner().plan(QUESTION))
            if status != "planned" or plan != EXPECTED_PLAN:
                return skip, _error("offline_plan_mismatch")
            return skip, _record("ok", result="Offline rule planner smoke matched; no model inference.")
        except Exception as exc:
            return skip, _error("offline_planning_smoke_failed", exc)

    try:
        from nse_research.ollama_client import OllamaPlanner, local_request
        # No connection configuration, proxy, host override, auto-pull, or redirects.
        def request(path, payload=None):
            return local_request(path, payload, timeout=75 if path == "/api/chat" else 5)

        planner = OllamaPlanner(model, request=request)
        planner._verify_local()
        provenance = _safe_local_provenance(planner.provenance)
        connection = _record("ok", model=model, **provenance)
    except Exception as exc:
        return (_error("local_model_unavailable", exc,
                       hint="Start local-only Ollama on 127.0.0.1:11434 and ensure selected model is installed."),
                _record("not_run", reason="Local Ollama preflight failed."))

    if not smoke:
        return connection, _record("not_run", reason="Pass --smoke to validate actual local model output.")

    start = perf_counter()
    try:
        from nse_research.agent import validate_proposal

        # Test the raw model, not a fallback, against an independent fixed plan.
        status, plan = validate_proposal(planner.plan(QUESTION))
        elapsed = round(perf_counter() - start, 4)
        if status != "planned":
            return connection, _error("model_declined_supported_question", elapsed_s=elapsed,
                                      hint="The live local planner did not produce a plan for the smoke question.")
        if plan != EXPECTED_PLAN:
            return connection, _error("model_plan_mismatch", elapsed_s=elapsed,
                                      hint="The model changed the required financial operation or scope.")
        return connection, _record("ok", elapsed_s=elapsed,
                                   result="Exact raw-model structured plan matched.")
    except Exception as exc:
        return connection, _error("local_planning_smoke_failed", exc,
                                  elapsed_s=round(perf_counter() - start, 4),
                                  hint="Local model inference or structured-output validation failed.")


def check_neural(embedding, reranker, method, snapshots, smoke):
    """No synthetic ranking quality claim: just prove finite, complete output."""
    if not smoke:
        return _record("not_run", reason="Pass --smoke to validate actual local transformer inference.")
    if method == "sparse":
        return _record("not_run", reason="No local neural backends selected.")
    if snapshots["embedding"]["status"] != "ok" or (
            method == "reranked" and snapshots["reranker"]["status"] != "ok"):
        return _record("not_run", reason="Required snapshot checks failed.")

    start = perf_counter()
    dense = ranker = None
    try:
        # No implicit model downloads. Set before importing HF/transformers.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        from nse_research.local_models import LocalDense, LocalReranker
        from nse_research.retrieval import Chunk, search

        dense = LocalDense(embedding)
        ranker = LocalReranker(reranker) if method == "reranked" else None
        texts = ("A synthetic passage about weather.", "A synthetic passage about bicycle maintenance.")
        passages = [Chunk(f"synthetic-{i}", "SYNTHETIC", "none", "none", text,
                          "none", "none", "", 0, "") for i, text in enumerate(texts)]
        ranked = search("How do I maintain a bicycle?", passages, method=method,
                        dense=dense, reranker=ranker, top_k=len(passages))
        if len(ranked) != len(passages) or {h["chunk"]["id"] for h in ranked} != {p.id for p in passages}:
            raise ValueError("Incomplete synthetic ranking")
        return _record("ok", method=method, elapsed_s=round(perf_counter() - start, 4),
                       ranked_count=len(ranked), result="Synthetic retrieval executed with all candidate IDs.",
                       dense_backend=dense.version.get("backend") if isinstance(dense.version,dict) else None)
    except Exception as exc:
        return _error("local_neural_smoke_failed", exc,
                      elapsed_s=round(perf_counter() - start, 4),
                      hint="Check local snapshot completeness and ML package compatibility.")
    finally:
        for model in (ranker,dense):
            if model is not None:
                model.close()


def diagnose(args):
    checks = {}
    checks["packages"] = check_packages(args.method)
    checks["pdfs"] = {"TCS": check_pdf(args.tcs_pdf, "TCS"),
                      "INFY": check_pdf(args.infy_pdf, "INFY")}
    checks["snapshots"] = {"embedding": check_snapshot(args.embedding_model, args.method != "sparse"),
                           "reranker": check_snapshot(args.reranker_model, args.method == "reranked")}
    checks["ollama"], checks["planning_smoke"] = check_ollama(
        args.ollama_model, smoke=args.smoke, offline=args.offline)
    checks["neural_smoke"] = check_neural(args.embedding_model, args.reranker_model, args.method,
                                         checks["snapshots"], args.smoke)
    results = [*checks["packages"].values(), *checks["pdfs"].values(),
               *checks["snapshots"].values(), checks["ollama"],
               checks["planning_smoke"], checks["neural_smoke"]]
    failed = any(r["status"] == "error" for r in results)
    return {
        "report_version": "v1-doctor-1",
        "status": "failed" if failed else ("smoke_passed" if args.smoke else "preflight_passed"),
        "scope": "Local setup and optional synthetic smoke only; not financial answer or model quality evaluation.",
        "environment": {"python": platform.python_version(), "system": platform.system(),
                        "machine": platform.machine()},
        "retrieval_method": args.method, "planner": "offline" if args.offline else args.ollama_model,
        "checks": checks,
        "next": ("Resolve failed checks and rerun this command." if failed else
                 "Run the demo using the same exact snapshot paths and actual permitted document-use basis."),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tcs-pdf", default=os.environ.get("NSE_RESEARCH_TCS_PDF"))
    p.add_argument("--infy-pdf", default=os.environ.get("NSE_RESEARCH_INFY_PDF"))
    p.add_argument("--embedding-model", default=os.environ.get("EMBEDDING_MODEL"))
    p.add_argument("--reranker-model", default=os.environ.get("RERANKER_MODEL"))
    p.add_argument("--ollama-model", choices=MODEL_TAGS, default=MODEL_TAGS[0])
    p.add_argument("--offline", action="store_true", help="No Ollama connection; rule-based planner mode.")
    p.add_argument("--method", choices=("sparse", "dense", "hybrid", "reranked"), default="reranked")
    p.add_argument("--smoke", action="store_true", help="Actually run small local-model/transformer inference tests.")
    args = p.parse_args(argv)
    # Libraries may emit progress output. Keep machine-readable stdout as one
    # JSON object instead of embedding upstream console messages/private paths.
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        result = diagnose(args)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 1 if result["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
