"""Summarize saved local v1 evaluation JSON; never runs models or invents scores.

Usage: python -m tools.v1_report /tmp/nse-v1-eval.json /tmp/nse-v1-answers.json
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics

RETRIEVAL = ("sparse", "dense", "hybrid", "reranked")
ANSWER = ("llm_only", "dense", "hybrid", "reranked")
SOURCES = ("model", "offline", "offline_fallback")
FALLBACK_REASONS = ("invalid_plan", "scope_mismatch", "provider_unavailable", "provider_declined")
STATUS = ("planned", "clarify", "unsupported", "unavailable", "error")
ARM_STATUS = ("measured", "not_run", "error")
MAX_FILE = 10 * 1024 * 1024


def load_report(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE:
        raise ValueError("Report exceeds 10 MiB")
    def reject_constant(value):
        raise ValueError("Non-finite JSON number: " + value)
    report = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    if (not isinstance(report, dict) or report.get("benchmark") != "v1-dev-1"
            or report.get("status") != "development_only"):
        raise ValueError("Expected v1-dev-1 development report")
    if "retrieval" not in report and "arms" not in report:
        raise ValueError("Expected evaluation or answering report")
    return report


def pct(value):
    if (type(value) in (int, float) and math.isfinite(value)
            and 0 <= value <= 1):
        return f"{100 * value:.2f}%"
    return "—"


def count(value):
    return str(value) if type(value) is int and value >= 0 else "—"


def fraction(numerator, denominator):
    if (type(numerator) is int and type(denominator) is int
            and 0 <= numerator <= denominator and denominator > 0):
        return f"{numerator}/{denominator} ({pct(numerator / denominator)})"
    return "—"


def milliseconds(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return f"{value:.2f}"
    return "—"


def compact_text(value):
    # A report may record an exception label. Keep output to one line and
    # prevent it from breaking Markdown tables or terminal formatting.
    if not isinstance(value, str):
        return "—"
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())[:300].replace("|", "/")


def obj(value):
    return value if isinstance(value, dict) else {}


def arm_status(arm):
    status = arm.get("status")
    if status not in ARM_STATUS:
        return "missing/invalid"
    return status


def table(headers, rows):
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def label_counts(counter):
    return ", ".join(f"{k}: {v}" for k, v in sorted(counter.items())) or "none recorded"


def version_summary(versions):
    lines = []
    versions = obj(versions)
    # Allowlist reproducibility metadata; never echo arbitrary model config.
    fields = ("provider", "model", "backend", "model_sha256", "digest",
              "runtime", "prompt_version", "sentence_transformers", "faiss_cpu")
    for role in ("llm", "dense", "reranker"):
        details = obj(versions.get(role))
        values = [f"{key}={compact_text(details[key])}" for key in fields
                  if key in details and isinstance(details[key], str)]
        if values:
            lines.append(role + " version: " + ", ".join(values))
    return lines


def planner_summary(planner):
    planner = obj(planner)
    status = arm_status(planner)
    lines = ["### Planner and closed-tool workflow", f"Status: {status}"]
    if status != "measured":
        return lines + ["Reason: " + compact_text(planner.get("reason"))]
    provider = obj(planner.get("model_version"))
    if provider:
        lines.append("Configured planner: " + compact_text(provider.get("provider")) +
                     " / " + compact_text(provider.get("model")))
        lines.extend(version_summary({"llm": provider}))
    lines.append("Exact planned dispositions: " + fraction(planner.get("exact_matches"), planner.get("count")))
    confirmation = obj(planner.get("simulated_confirmation"))
    if confirmation:
        lines.extend([
            "Simulated confirmation – executed: " + count(confirmation.get("executed")) +
            " of " + count(confirmation.get("denominator")) + " questions",
            "Simulated confirmation – correct end-to-end dispositions: " +
            fraction(confirmation.get("end_to_end_matches"), confirmation.get("denominator")),
            "This score includes correct nonexecution dispositions; it is not model-only answer accuracy.",
        ])
    rows = planner.get("per_question")
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    if not rows:
        lines.append("Per-question planning provenance unavailable.")
        return lines
    for column, label in (("proposal_latency_ms", "Median proposal"),
                          ("total_latency_ms", "Median complete workflow")):
        values = [r[column] for r in rows if milliseconds(r.get(column)) != "—"]
        if values:
            lines.append(label + " latency: " + milliseconds(statistics.median(values)) + " ms")
    statuses = Counter(r["status"] for r in rows if r.get("status") in STATUS)
    lines.append("Proposal dispositions: " + label_counts(statuses))
    source_counts = Counter(
        r["planning_source"] if r.get("planning_source") in SOURCES else "unrecorded"
        for r in rows
    )
    lines.append("Planning sources (all question dispositions): " + label_counts(source_counts))
    fallback_counts = Counter(
        r["fallback_reason"] if r.get("fallback_reason") in FALLBACK_REASONS else "unrecorded"
        for r in rows if r.get("planning_source") == "offline_fallback"
    )
    if fallback_counts:
        lines.append("Fallback reasons: " + label_counts(fallback_counts))
    provider_reasons = Counter(
        r["fallback_reason"] for r in rows if r.get("fallback_reason") in FALLBACK_REASONS
        and r.get("planning_source") != "offline_fallback"
    )
    if provider_reasons:
        lines.append("Provider refusal/failure reasons without fallback: " + label_counts(provider_reasons))
    model_rows = [r for r in rows if r.get("planning_source") == "model"]
    model_planned = [r for r in model_rows if r.get("status") == "planned"]
    if model_rows:
        lines.append("Model-source exact dispositions: " +
                     fraction(sum(r.get("match") is True for r in model_rows), len(model_rows)) +
                     " (conditional on recorded model-source questions; not an all-question LLM accuracy estimate)")
        lines.append("Model-source accepted planned proposals: " +
                     count(sum(r.get("match") is True for r in model_planned)))
    if source_counts["unrecorded"]:
        lines.append("Unrecorded sources include older-report rows or pre-planner dispositions; "
                     "they cannot establish model inference, fallback, or provider refusal.")
    if fallback_counts:
        lines.append("Fallback-assisted results must not be attributed to LLM-only performance.")
    return lines


def retrieval_summary(report):
    lines = ["### Retrieval", "Questions with relevant gold cells: " + count(report.get("retrieval_question_count"))]
    lines.extend(version_summary(report.get("model_versions")))
    retrieval = obj(report.get("retrieval"))
    rows = []
    for name in RETRIEVAL:
        arm = obj(retrieval.get(name))
        status = arm_status(arm)
        measured = status == "measured"
        metrics = obj(arm.get("metrics")) if measured else {}
        latency = obj(arm.get("latency_ms")) if measured else {}
        rows.append([name, status, count(arm.get("count")) if measured else "—",
                     pct(metrics.get("recall@1")), pct(metrics.get("recall@3")), pct(metrics.get("recall@5")),
                     pct(metrics.get("mrr")), pct(metrics.get("ndcg@5")),
                     milliseconds(latency.get("median")),
                     "—" if measured else compact_text(arm.get("reason"))])
    lines += table(["Method", "Status", "N", "R@1", "R@3", "R@5", "MRR", "nDCG@5",
                    "Median ms", "Reason"], rows)
    tools = obj(report.get("gold_plan_tools"))
    lines += ["", "Gold-plan deterministic checks: " +
              (fraction(tools.get("exact_matches"), tools.get("count"))
               if arm_status(tools) == "measured" else arm_status(tools))]
    return lines


def answer_summary(report):
    lines = ["### Isolated LLM answering (not production)", "Subset: " +
             compact_text(report.get("subset")) + ", questions: " +
             count(report.get("question_count")) + "/" + count(report.get("full_question_count"))]
    if report.get("subset") != "all":
        lines.append("Prefix-limited run; the question mix may be biased.")
    lines.extend(version_summary(report.get("versions")))
    arms = obj(report.get("arms"))
    rows = []
    for name in ANSWER:
        arm = obj(arms.get(name))
        status = arm_status(arm)
        measured = status == "measured"
        # Error arms may contain attempt counts, but should not appear as
        # measured accuracy. No-payload failures are not evidence of abstention.
        attempted = status in ("measured", "error")
        counts = obj(arm.get("counts")) if attempted else {}
        rates = obj(arm.get("rates")) if measured else {}
        latency = obj(arm.get("latency_ms")) if attempted else {}
        rows.append([name, status, fraction(counts.get("returned_payload"), arm.get("count")) if attempted else "—",
                     pct(rates.get("valid_response")), pct(rates.get("status_accuracy")),
                     pct(rates.get("exact_answer_accuracy")), pct(rates.get("numeric_accuracy")),
                     pct(rates.get("fully_grounded_accuracy")), pct(rates.get("citation_precision")),
                     pct(rates.get("citation_recall")), pct(rates.get("unsupported_numeric_claim_rate")),
                     milliseconds(latency.get("median"))])
        if not measured:
            reason = compact_text(arm.get("reason"))
            if reason == "—" and status == "error":
                reason = "No returned payload; exact failure source not recorded."
            lines.append(f"- {name}: {status}; {reason}")
    lines += table(["Arm", "Status", "Payload / N", "Valid", "Status acc.", "Exact",
                    "Numeric", "Grounded", "Cit. P", "Cit. R", "Unsupported numeric",
                    "Median ms"], rows)
    lines.append("Null or undefined denominators are shown as —, not zero. "
                 "Citation/unsupported-claim rates are conditional on emitted claims/links; "
                 "transport failures cannot be counted as successful abstentions.")
    return lines


def render(report):
    lines = [
        "## " + compact_text(report.get("benchmark")) + " — development only",
        "Questions: " + count(report.get("question_count")) +
        "; approved cells: " + count(report.get("corpus_size")),
        "Cutoff: " + compact_text(report.get("as_of")) +
        "; manifest: " + compact_text(report.get("snapshot_manifest_sha256")),
        "Scope: tiny shared-source benchmark; these are descriptive development results, not "
        "held-out generalization, investment outcomes, or proof of production readiness.",
        "",
    ]
    if "retrieval" in report:
        lines += retrieval_summary(report) + [""] + planner_summary(report.get("planner"))
    if "arms" in report:
        lines += answer_summary(report)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", help="Saved evaluation or answering JSON file(s)")
    args = parser.parse_args(argv)
    try:
        reports = [load_report(path) for path in args.reports]
        for i, report in enumerate(reports):
            if i:
                print("\n---\n")
            print(render(report))
        if len(reports) > 1:
            print("\nReports above are displayed separately. Before comparing runs, check the "
                  "benchmark scope, question subset, model versions and evidence manifests; "
                  "do not pool unmatched results.")
    except (ValueError, OSError, UnicodeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
