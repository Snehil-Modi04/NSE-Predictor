"""Disposable, exact-source portfolio demo. No production approval or PDF retention."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from nse_research import store
from nse_research.__main__ import read_pdf, extract_isolated
from nse_research.parser import PARSER_VERSION
from nse_research.profiles import PROFILES

ROOT = Path(__file__).resolve().parents[1]
EXACT = {
    "TCS": "abcb3a799b4c6d5fb8f8e4493171399feeb731229488a9d5cc0e938d98ff2726",
    "INFY": "b8408ec20269ffde30e564b4d117eca1a48d6b8062a4ce39669cde8fefcfadaf",
}


def prepare_demo(directory, pdfs, authorization):
    if not isinstance(authorization, str) or not authorization.strip() or len(authorization) > 350:
        raise ValueError("Record permitted private development use of both original files")
    # Hash both before doing any writes. Exact reviewed versions only.
    sources = {s: read_pdf(pdfs[s]) for s in EXACT}
    for s, raw in sources.items():
        if hashlib.sha256(raw).hexdigest() != EXACT[s]:
            raise ValueError(s + " PDF differs from independently checked original; no demo review")
    for symbol, raw in sources.items():
        template = store.read_json(ROOT/"docs"/"review_templates"/(symbol+"-quarters.json"))
        cells = extract_isolated(raw, symbol, include_comparatives=True)
        document_id, _ = store.import_document(directory, PROFILES[symbol], raw, cells,
                        parser_version=PARSER_VERSION, authorization=authorization + " | disposable demo only",
                        retain=False)
        template.update(document_id=document_id, sha256=EXACT[symbol], reviewer="previously-reviewed-exact-file-demo")
        store.approve(directory, raw, template)
    return directory


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("evaluate","answers","serve"))
    p.add_argument("--tcs-pdf", default=os.getenv("NSE_RESEARCH_TCS_PDF"), type=Path, help="Exact local PDF path (or NSE_RESEARCH_TCS_PDF)")
    p.add_argument("--infy-pdf", default=os.getenv("NSE_RESEARCH_INFY_PDF"), type=Path, help="Exact local PDF path (or NSE_RESEARCH_INFY_PDF)")
    p.add_argument("--authorization", default=os.getenv("NSE_DEMO_AUTHORIZATION"), help="Actual authorization basis for private demo use; no credentials (or NSE_DEMO_AUTHORIZATION)")
    p.add_argument("--embedding-model", default=os.getenv("EMBEDDING_MODEL"), help="Local snapshot directory (or EMBEDDING_MODEL)")
    p.add_argument("--reranker-model", default=os.getenv("RERANKER_MODEL"), help="Local snapshot directory (or RERANKER_MODEL)")
    p.add_argument("--ollama-model", choices=("qwen2.5:7b","qwen2.5:3b"))
    p.add_argument("--method", choices=("sparse","dense","hybrid","reranked"), default="sparse")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--limit", type=int, help="Optional prespecified prefix for isolated answer comparison")
    p.add_argument("--openai-model", choices=("gpt-6.1-terra",))
    p.add_argument("--strict-planner", action="store_true", help="Serve: disable local deterministic recovery")
    p.add_argument("--offline", action="store_true", help="Use bounded local rules; no LLM or API calls")
    p.add_argument("--allow-cloud-evidence", action="store_true")
    args = p.parse_args(argv)
    if not args.tcs_pdf or not args.infy_pdf or not (args.authorization or "").strip():
        p.error("Set both exact PDF paths and actual authorization using flags or the documented environment variables")
    if args.strict_planner and args.action != "serve":
        p.error("--strict-planner applies only to serve; evaluate already uses strict planning")
    if sum(bool(x) for x in (args.ollama_model, args.openai_model, args.offline)) > 1:
        p.error("Select one planner provider")
    if args.offline and args.action == "answers":
        p.error("The four answer-comparison arms require a real LLM; use evaluate for the offline baseline")
    try:
        # Temporary directory is outside repository and erased when normal run exits.
        with tempfile.TemporaryDirectory(prefix="nse-v1-private-demo-") as d:
            prepare_demo(d, {"TCS": args.tcs_pdf,"INFY": args.infy_pdf}, args.authorization)
            common = ["--data-dir",d]
            if args.offline or (args.action != "answers" and not args.ollama_model and not args.openai_model):
                common += ["--offline"]
            if args.openai_model:
                common += ["--openai-model",args.openai_model]
            if args.allow_cloud_evidence:
                common += ["--allow-cloud-evidence"]
            if args.embedding_model:
                common += ["--embedding-model", args.embedding_model]
            if args.reranker_model:
                common += ["--reranker-model", args.reranker_model]
            if args.action == "evaluate":
                from tools.evaluate_v1 import main as evaluate
                if args.ollama_model:
                    common += ["--ollama-model",args.ollama_model,"--planner-retrieval-method",args.method]
                if args.openai_model or "--offline" in common:
                    common += ["--planner-retrieval-method",args.method]
                return evaluate(common)
            if args.action == "answers":
                from tools.evaluate_v1_answers import main as compare_answers
                if args.ollama_model:
                    common += ["--ollama-model",args.ollama_model]
                if args.limit is not None:
                    common += ["--limit",str(args.limit)]
                return compare_answers(common)
            from nse_research.v1_web import main as serve
            if args.strict_planner:
                common += ["--strict-planner"]
            return serve(common + ["--model",args.ollama_model or "qwen2.5:7b",
                                   "--method",args.method,"--port",str(args.port)])
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
