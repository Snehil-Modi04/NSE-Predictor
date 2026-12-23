"""Render only verified facts from a validated Phase 0 answer bundle."""
from .profiles import METRICS, PROFILES

LABELS = {"revenue_operations": "Revenue from operations", "profit_owners": "Profit attributable to owners"}


def markdown(bundle):
    docs = {d["id"]: d for d in bundle["documents"]}
    cells = {c["id"]: c for c in bundle["cells"]}
    facts = {f["id"]: f for f in bundle["facts"]}
    values = {}
    for claim in bundle["answer"]["claims"]:
        fact = facts[claim["value_id"]]
        cell = cells[fact["cell_id"]]
        doc = docs[cell["document_id"]]
        values[fact["period_end"], doc["symbol"], fact["metric"]] = (
            f'{fact["value"]} [p. {cell["page"]}]({doc["source_url"]}#page={cell["page"]})'
        )
    for gap in bundle["answer"]["gaps"]:
        key = gap["period_end"], gap["symbol"], gap["metric"]
        references = []
        for cid in gap["cell_ids"]:
            cell = cells[cid]
            doc = docs[cell["document_id"]]
            references.append(f'[p. {cell["page"]}]({doc["source_url"]}#page={cell["page"]})')
        values[key] = "Unavailable (" + gap["reason"] + ")" + (" " + ", ".join(references) if references else "")
    lines = ["Consolidated Ind AS · discrete quarters · INR crore", "",
             f"Cutoff {bundle['request']['as_of']} · {bundle['request']['mode']} history · {bundle['answer']['status']}",
             "", "| Quarter ended | Issuer | " + " | ".join(LABELS[m] for m in METRICS) + " |",
             "| --- | --- | ---: | ---: |"]
    for period in bundle["request"]["quarter_ends"]:
        for symbol in PROFILES:
            lines.append("| " + period + " | " + symbol + " | " + " | ".join(values[period,symbol,m] for m in METRICS) + " |")
    if bundle["request"]["mode"] == "public":
        lines.extend(["", "Exact-version public release evidence is unavailable for this pilot."])
    return "\n".join(lines)
