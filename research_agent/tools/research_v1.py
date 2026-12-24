"""Offline research v1 CLI: scope-controlled retrieval and financial calculations."""
import argparse
import json

from nse_research import store
from nse_research.profiles import WINDOW, PROFILES, METRICS
from nse_research.retrieval import chunks, load_snapshot, search
from nse_research.research_tools import OPERATIONS, execute, required_periods


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--symbols", nargs="+", choices=PROFILES, required=True)
    p.add_argument("--periods", nargs="+", choices=WINDOW, required=True)
    p.add_argument("--as-of", default=None)
    p.add_argument("--mode", choices=("observed", "public"), default="observed")
    p.add_argument("--query", required=True)
    p.add_argument("--operation", choices=OPERATIONS, default="facts")
    p.add_argument("--metric", choices=METRICS, default="revenue_operations")
    p.add_argument("--method", choices=("sparse","dense","hybrid","reranked"), default="sparse")
    p.add_argument("--embedding-model", default=None)
    p.add_argument("--reranker-model", default=None)
    args = p.parse_args(argv)
    try:
        periods = required_periods(args.periods, args.operation)
        bundle = load_snapshot(args.data_dir, as_of=args.as_of or store.now(), mode=args.mode,
                               symbols=args.symbols, periods=periods)
        dense = reranker = None
        if args.method != "sparse":
            from nse_research.local_models import LocalDense, LocalReranker
            if not args.embedding_model:
                raise ValueError("Local embedding snapshot required")
            dense = LocalDense(args.embedding_model)
            if args.method == "reranked":
                if not args.reranker_model:
                    raise ValueError("Local reranker snapshot required")
                reranker = LocalReranker(args.reranker_model)
        all_chunks = chunks(bundle, args.symbols, periods)
        ranked = search(args.query, all_chunks, method=args.method, dense=dense, reranker=reranker)
        calculation = execute(bundle, symbols=args.symbols, periods=args.periods,
                              operation=args.operation, metric=args.metric)
        result = {"retrieval": {"method": args.method, "corpus_size": len(all_chunks),
                                "model": dense.version if dense else None,
                                "reranker": reranker.version if reranker else None,
                                "hits": ranked}, "calculation": calculation}
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, ImportError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
