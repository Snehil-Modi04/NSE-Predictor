"""Interactive local research planning and confirmed tool execution."""
import argparse
import json
import sys

from nse_research.agent import ResearchAgent
from nse_research.ollama_client import MODEL_TAGS, OllamaPlanner
from nse_research import store


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--question", required=True)
    p.add_argument("--model", choices=MODEL_TAGS, default=MODEL_TAGS[0])
    p.add_argument("--method", choices=("sparse","dense","hybrid","reranked"), default="sparse")
    p.add_argument("--embedding-model")
    p.add_argument("--reranker-model")
    p.add_argument("--mode", choices=("observed","public"), default="observed")
    p.add_argument("--as-of")
    p.add_argument("--plan-only", action="store_true")
    p.add_argument("--openai-model", choices=("gpt-6.1-terra",))
    p.add_argument("--offline", action="store_true", help="Use bounded local rules; no LLM or API calls")
    p.add_argument("--allow-cloud-evidence", action="store_true")
    args = p.parse_args(argv)
    try:
        from nse_research.openai_client import make_planner
        planner, selector = make_planner(args.openai_model, args.model, args.allow_cloud_evidence, offline=args.offline)
        dense = reranker = None
        if args.method != "sparse":
            from nse_research.local_models import LocalDense, LocalReranker
            if not args.embedding_model:
                p.error("--embedding-model required")
            dense = LocalDense(args.embedding_model)
            if args.method == "reranked":
                if not args.reranker_model:
                    p.error("--reranker-model required")
                reranker = LocalReranker(args.reranker_model)
        agent = ResearchAgent(args.data_dir, planner, args.method, dense, reranker, selector=selector)
        cutoff = store.clock(args.as_of) if args.as_of else store.now()
        if cutoff > store.now():
            p.error("Availability cutoff is in the future")
        from nse_research.offline import PUBLIC
        import re
        if re.search(PUBLIC,args.question,re.I) and args.mode != "public":
            p.error("Select --mode public for this question")
        proposal = agent.propose(args.question)
        print(json.dumps({"proposal": proposal, "mode": args.mode, "as_of": cutoff}, indent=2))
        if proposal["status"] != "planned":
            return 1 if proposal["status"] == "unavailable" else 0
        if args.plan_only:
            return 0
        if not sys.stdin.isatty():
            p.error("Interactive confirmation required. Use --plan-only for noninteractive output.")
        if input("Execute exactly this plan? Type YES: ").strip() != "YES":
            print("Cancelled. No financial tools executed.")
            return 0
        answer = agent.execute_confirmed(args.question, proposal["plan"], mode=args.mode, as_of=cutoff)
        print(json.dumps(answer, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        p.error(f"Research workflow unavailable ({type(exc).__name__})")


if __name__ == "__main__":
    raise SystemExit(main())
