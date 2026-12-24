"""Offline development retrieval and closed-tool evaluation, no benchmark leakage.

Run only against an approved local catalogue containing the two exact reviewed
PDF versions. No automatic downloads and no raw PDFs stored or exported.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
import math
from pathlib import Path
import statistics
import time

from nse_research import store
from nse_research.profiles import WINDOW, PROFILES, METRICS
from nse_research.retrieval import chunks, load_snapshot, search
from nse_research.research_tools import execute

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "docs" / "v1-dev-benchmark.json"
KS = (1, 3, 5)


def key(record):
    return record["symbol"], record["period"], record["metric"]


def load_benchmark(path=BENCHMARK):
    benchmark = json.loads(Path(path).read_text())
    if (benchmark["version"], benchmark["status"]) != ("v1-dev-1", "development_only"):
        raise ValueError("Unrecognized development benchmark")
    corpus = {key(s): Decimal(s["value"]) for s in benchmark["corpus"]}
    if len(corpus) != len(benchmark["corpus"]) or len(corpus) != 10:
        raise ValueError("Benchmark expected exactly ten distinct reviewed source cells")
    ids = set()
    for item in benchmark["items"]:
        if item["id"] in ids:
            raise ValueError("Duplicate benchmark question ID")
        ids.add(item["id"])
        gold = {key(s): Decimal(s["value"]) for s in item["expected_spans"]}
        if len(gold) != len(item["expected_spans"]) or any(corpus.get(k) != v for k, v in gold.items()):
            raise ValueError("Unknown or inconsistent relevance label")
        if item["mode"] not in ("observed", "public"):
            raise ValueError("Unknown benchmark availability mode")
        if item["mode"] == "public" and gold:
            raise ValueError("No verified public release time for these exact versions")
    return benchmark


def check_corpus(bundle, benchmark):
    """Refuse stale, mutated, extra-source or partially approved catalogues."""
    passage_list = chunks(bundle, tuple(PROFILES), WINDOW)
    expected = {key(s): Decimal(s["value"]) for s in benchmark["corpus"]}
    actual = {}
    facts = {f["id"]: f for f in bundle["facts"]}
    for p in passage_list:
        k = (p.symbol, p.period, p.metric)
        if k in actual:
            raise ValueError("Duplicate corpus evidence")
        source = benchmark["sources"][p.symbol]
        if p.sha256 != source["sha256"] or p.page != source["page"]:
            raise ValueError("Benchmark requires the exact reviewed source versions")
        actual[k] = Decimal(facts[p.id]["value"])
    if actual != expected:
        raise ValueError("Benchmark corpus mismatch: require all ten reviewed cells and no additional facts")
    return passage_list


def score_rank(ranking, relevant):
    """Binary relevance, duplicate hits counted at most once.

    A no-gold question has no defined Recall/MRR/nDCG and is excluded; it
    remains in the separate tool/planner evaluation.
    """
    if not relevant:
        raise ValueError("Retrieval metrics undefined with no relevant cells")
    if len(ranking) != len(set(ranking)):
        raise ValueError("Duplicate ranked cell")
    out = {"mrr": next((1.0 / rank for rank, k in enumerate(ranking, 1) if k in relevant), 0.0)}
    for k in KS:
        rel = [candidate in relevant for candidate in ranking[:k]]
        out[f"recall@{k}"] = sum(rel) / len(relevant)
        dcg = sum(1 / math.log2(i + 2) for i, is_relevant in enumerate(rel) if is_relevant)
        ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
        out[f"ndcg@{k}"] = dcg / ideal
    return out


def summarize(rows):
    return {k: statistics.mean(row[k] for row in rows) for k in rows[0]} if rows else {}


def measured_retrieval(benchmark, passages, method, *, dense=None, reranker=None):
    results = []
    for item in benchmark["items"]:
        relevant = {key(s) for s in item["expected_spans"]}
        if not relevant:
            continue
        # Deliberately use same *full* ten-cell corpus for every method. Expected
        # issuer/date/metric scope is never used to filter or boost candidates.
        start = time.perf_counter()
        ranked = search(item["question"], passages, method=method, dense=dense, reranker=reranker, top_k=5)
        elapsed = time.perf_counter() - start
        ids = [key(hit["chunk"]) for hit in ranked]
        results.append({"id": item["id"], **score_rank(ids, relevant),
                        "latency_ms": elapsed * 1000})
    metric_rows = [{k: v for k, v in row.items() if k not in ("id", "latency_ms")} for row in results]
    times = [r["latency_ms"] for r in results]
    return {"status": "measured", "count": len(results),
            "metrics": summarize(metric_rows),
            "latency_ms": {"mean": statistics.mean(times), "median": statistics.median(times)} if times else {},
            "per_question": results}


def evaluate_retrieval(benchmark, passages, dense=None, reranker=None, *, dense_error=None, reranker_error=None):
    configs = ("sparse", "dense", "hybrid", "reranked")
    arms = {}
    for method in configs:
        if method != "sparse" and dense is None:
            arms[method] = {"status": "not_run", "reason": dense_error or "No local embedding snapshot configured"}
            continue
        if method == "reranked" and reranker is None:
            arms[method] = {"status": "not_run", "reason": reranker_error or "No local reranker snapshot configured"}
            continue
        try:
            arms[method] = measured_retrieval(benchmark, passages, method, dense=dense, reranker=reranker)
        except (RuntimeError, ValueError, OSError, ImportError) as e:
            arms[method] = {"status": "error", "reason": type(e).__name__}
    return arms


def canonical_plan(plan):
    """Do not treat reordered peer operands as equivalent."""
    result = dict(plan)
    if result["operation"] != "peer_difference":
        result["symbols"] = sorted(result["symbols"])
    result["periods"] = sorted(result["periods"])
    return result


def row_key(r):
    return r["symbol"], r["period"], r["metric"], r["unit"]


def score_tool(item, answer):
    expected = {row_key(r): r["value"] for r in item["expected_rows"]}
    actual = {row_key(r): r["value"] for r in answer["rows"]}
    # Missing outputs must be represented explicitly, not silently omitted.
    correct = (len(actual) == len(answer["rows"]) and expected.keys() == actual.keys()
               and all(actual[k] is None if v is None else
                       (actual[k] is not None and Decimal(actual[k]) == Decimal(v)) for k, v in expected.items()))
    gold_sources = {key(s) for s in item["expected_spans"]}
    actual_sources = {key(s) for r in answer["rows"] for s in r["sources"]}
    return {"values_match": correct, "status_match": answer["status"] == item["expected_status"],
            "source_cells_match": actual_sources == gold_sources}


def evaluate_tools(benchmark, bundles):
    """Gold-plan, deterministic-tool sanity check; not LLM or end-to-end accuracy."""
    details = []
    for item in benchmark["items"]:
        if item["expected_plan"] is None:
            continue
        answer = execute(bundles[item["mode"]], **item["expected_plan"])
        scores = score_tool(item, answer)
        details.append({"id": item["id"], **scores})
    return {"status": "measured", "count": len(details),
            "exact_matches": sum(all(v for k, v in r.items() if k != "id") for r in details),
            "per_question": details}


def evaluate_planner(benchmark, propose, *, execute_confirmed=None, as_of=None):
    """Use actual proposals and never insert gold plans into the prompt.

    'unavailable' is a failure, not a correct abstention. If a confirmation
    callback is supplied, simulate a human accepting only the exact matching
    proposal. Execute that proposal (never the gold plan); nonmatching proposals
    count as failed, without tool execution. No claims of autonomous accuracy.
    """
    details = []
    for item in benchmark["items"]:
        start = time.perf_counter()
        end_to_end = False
        executed = False
        planning = {}
        try:
            reply = propose(item["question"])
            status = reply.get("status")
            trace = reply.get("trace") or {}
            if trace.get("planning_source") in ("model","offline","offline_fallback"):
                planning["planning_source"] = trace["planning_source"]
            if trace.get("fallback_reason") in ("invalid_plan","scope_mismatch","provider_unavailable","provider_declined"):
                planning["fallback_reason"] = trace["fallback_reason"]
            if item["expected_plan"] is None:
                correct = status in ("clarify", "unsupported")
            else:
                tasks = (reply.get("plan") or {}).get("tasks") or []
                correct = status == "planned" and len(tasks) == 1 and (
                    canonical_plan(tasks[0]) == canonical_plan(item["expected_plan"]))
            proposal_latency_ms = (time.perf_counter() - start) * 1000
        except (RuntimeError, ValueError, OSError, KeyError, TypeError):
            status, correct = "error", False
            proposal_latency_ms = (time.perf_counter() - start) * 1000
        if execute_confirmed and correct:
            if item["expected_plan"] is None:
                end_to_end = True
            else:
                executed = True
                try:
                    output = execute_confirmed(item["question"], reply["plan"],
                                               mode=item["mode"], as_of=as_of)
                    if len(output["results"]) != 1:
                        raise ValueError("Unexpected result count")
                    # Check complete answer status, exact numbers, missing values
                    # and source cells. Retrieval failure is tracked separately.
                    scores = score_tool(item, output["results"][0])
                    end_to_end = all(scores.values()) and output["status"] == item["expected_status"]
                except (RuntimeError, ValueError, OSError, KeyError, TypeError):
                    end_to_end = False
        row = {"id": item["id"], "status": status, "match": correct, **planning,
               "proposal_latency_ms": proposal_latency_ms}
        if execute_confirmed:
            row.update(executed=executed, end_to_end_match=end_to_end,
                       total_latency_ms=(time.perf_counter() - start) * 1000)
        details.append(row)
    result = {"status": "measured", "count": len(details),
              "exact_matches": sum(r["match"] for r in details),
              "status_counts": dict(Counter(r["status"] for r in details)),
              "per_question": details}
    if execute_confirmed:
        result["simulated_confirmation"] = {
            "executed": sum(r["executed"] for r in details),
            "end_to_end_matches": sum(r["end_to_end_match"] for r in details),
            "denominator": len(details)
        }
    return result


def evaluate(directory, as_of=None, *, dense=None, reranker=None, dense_error=None, reranker_error=None, propose=None, execute_confirmed=None, planner_error=None, planner_version=None):
    benchmark = load_benchmark()
    cutoff = as_of or store.now()
    bundles = {mode: load_snapshot(directory, as_of=cutoff, mode=mode, symbols=list(PROFILES), periods=list(WINDOW))
               for mode in ("observed", "public")}
    passages = check_corpus(bundles["observed"], benchmark)
    if chunks(bundles["public"], tuple(PROFILES), WINDOW):
        raise ValueError("Unexpected verified publication proof in frozen development corpus")
    results = evaluate_retrieval(benchmark, passages, dense=dense, reranker=reranker,
                                 dense_error=dense_error, reranker_error=reranker_error)
    return {"benchmark": benchmark["version"], "status": "development_only",
            "scope": benchmark["description"], "corpus_size": len(passages),
            "question_count": len(benchmark["items"]),
            "retrieval_question_count": sum(bool(i["expected_spans"]) for i in benchmark["items"]),
            "no_gold_question_count": sum(not i["expected_spans"] for i in benchmark["items"]),
            "snapshot_manifest_sha256": bundles["observed"]["manifest_sha256"],
            "as_of": cutoff,
            "model_versions": {"dense": dense.version if dense else None,
                               "reranker": reranker.version if reranker else None},
            "retrieval": results, "gold_plan_tools": evaluate_tools(benchmark, bundles),
            "planner": dict(evaluate_planner(benchmark, propose, execute_confirmed=execute_confirmed,
                                               as_of=cutoff), model_version=planner_version) if propose else {
                "status": "not_run", "reason": planner_error or "No local LLM planner configured"
            }}


def load_models(args):
    dense = reranker = None
    dense_error = reranker_error = None
    from nse_research.local_models import LocalDense, LocalReranker
    if args.embedding_model:
        try:
            dense = LocalDense(args.embedding_model)
        except (ImportError, RuntimeError, ValueError, OSError) as e:
            dense_error = "Local embedding initialization failed: " + type(e).__name__
    if args.reranker_model:
        try:
            reranker = LocalReranker(args.reranker_model)
        except (ImportError, RuntimeError, ValueError, OSError) as e:
            reranker_error = "Local reranker initialization failed: " + type(e).__name__
    return dense, reranker, dense_error, reranker_error


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--as-of", default=None, help="ISO-8601 catalogue receipt cutoff")
    p.add_argument("--embedding-model", default=None, help="Trusted local embedding snapshot directory")
    p.add_argument("--reranker-model", default=None, help="Trusted local cross-encoder snapshot directory")
    p.add_argument("--ollama-model", choices=("qwen2.5:7b", "qwen2.5:3b"),
                   help="Opt in to actual local LLM planning and simulated confirmation; substantial runtime")
    p.add_argument("--planner-retrieval-method", choices=("sparse", "dense", "hybrid", "reranked"),
                   default="sparse", help="Retrieval arm used for the confirmed LLM workflow")
    p.add_argument("--openai-model", choices=("gpt-6.1-terra",))
    p.add_argument("--offline", action="store_true", help="Use bounded local rules; no LLM or API calls")
    p.add_argument("--allow-cloud-evidence", action="store_true")
    args = p.parse_args(argv)
    if sum(bool(x) for x in (args.ollama_model, args.openai_model, args.offline)) > 1:
        p.error("Select one planner provider")
    try:
        dense, reranker, de, re = load_models(args)
        agent = planner = None
        planner_error = None
        if args.ollama_model or args.openai_model or args.offline:
            from nse_research.agent import ResearchAgent
            from nse_research.openai_client import make_planner
            try:
                planner, selector = make_planner(args.openai_model, args.ollama_model, args.allow_cloud_evidence, verify_local=True, offline=args.offline)
                agent = ResearchAgent(args.data_dir, planner=planner, selector=selector,
                                      method=args.planner_retrieval_method, dense=dense, reranker=reranker)
            except (RuntimeError, ValueError, OSError, ImportError) as e:
                planner_error = "Planner workflow unavailable: " + type(e).__name__
        report = evaluate(args.data_dir, args.as_of, dense=dense, reranker=reranker,
                          dense_error=de, reranker_error=re,
                          propose=agent.propose if agent else None,
                          execute_confirmed=agent.execute_confirmed if agent else None,
                          planner_error=planner_error,
                          planner_version=planner.provenance if agent else None)
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0 if report["retrieval"]["sparse"]["status"] == "measured" else 1
    except (ValueError, OSError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
