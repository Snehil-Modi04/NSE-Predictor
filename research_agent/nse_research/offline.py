"""Deliberately narrow, network-free financial intent parser.

Recognizes a supported research vocabulary; unknown words, unsupported units,
ambiguous mixed operations and company-specific scopes require clarification.
This is a rule baseline, not an LLM or unrestricted NLP parser.
"""
import re

VERSION = "bounded-intent-v2"

PROFIT = r"\b(?:parent[- ]attributable (?:quarterly |net )?profit|owner[- ]attributable profit|profit attributable to (?:owners|shareholders)|owners['’] (?:share of )?profit|owners['’] share of profit)\b"
REVENUE = r"\b(?:revenue from operations|operating revenues?|operating sales|revenues?)\b"
QOQ = r"\b(?:qoq|quarter[- ](?:on|over)[- ]quarter)\b"
YOY = r"\b(?:yoy|year[- ](?:on|over)[- ]year)\b"
RATIO = r"\b(?:ratio of|as (?:a )?percentage of|divided by|profit[- ]to[- ]revenue ratio)\b"
PEER = r"\b(?:minus|how much higher|difference)\b"
PUBLIC = r"\b(?:using )?public[- ]availability evidence only\b"
# Words remaining after stripping recognized issuers, dates, metrics and operators.
# Do not include arbitrary company names, units, quantities, or causal verbs.
FILLER = set("a an the what was were is how much did report reported retrieve show give list compare compute calculate for in on of from through between and to than as at quarter quarterly quarters ended ending end both with consolidated table percent percentage growth eight 8 financial figures figure amount value generate generated".split())


def intent(question):
    """Decompose explicit independent requests; do not infer omitted scopes."""
    clauses = [q.strip() for q in question.split(";")]
    if len(clauses) > 4 or any(not q for q in clauses):
        return None
    tasks = []
    for clause in clauses:
        result = _single_intent(clause)
        if result is None:
            return None
        tasks.extend(result["tasks"])
    if not 1 <= len(tasks) <= 4:
        return None
    plan = {"tasks":tasks}
    if len({(t["operation"],t["metric"],tuple(t["symbols"] if t["operation"]=="peer_difference" else sorted(t["symbols"])),tuple(t["periods"])) for t in tasks}) != len(tasks):
        return None
    return plan


def _single_intent(question):
    from .agent import ISSUERS, explicit_issuers, explicit_periods, ISO_PAT, MONTH_PAT, FISCAL_PAT, WINDOW, explicit_range, reporting_dates
    q = question.lower()
    # Conventional phrasing of this explicitly defined pilot ratio. Do not
    # equate generic "profit margin" or unqualified net profit with owners' profit.
    q = re.sub(r"\bprofit[- ]to[- ]revenue ratio\b",
               "parent-attributable profit divided by revenue", q)
    q = re.sub(r"\bwhat(?:'s|’s)\b", "what is", q)
    q = re.sub(r"\b(?:please|kindly)\b", "", q)
    symbols, periods = explicit_issuers(q), sorted(explicit_periods(q))
    if not symbols or not periods or set(periods)-set(WINDOW):
        return None
    if re.search(r"\b(?:eight|8) quarters?\b",q) and set(periods) != set(WINDOW):
        return None
    # Repeated issuer mentions may encode different issuer-specific requests.
    if any(len(list(p.finditer(q))) > 1 for p in ISSUERS.values()):
        # In a simple signed comparison, each name appears once.
        return None
    metrics = []
    if re.search(REVENUE, q):
        metrics.append("revenue_operations")
    if re.search(PROFIT, q):
        metrics.append("profit_owners")
    operations = [op for op, pat in (("qoq", QOQ), ("yoy", YOY),
                  ("profit_revenue_ratio", RATIO), ("peer_difference", PEER)) if re.search(pat,q)]
    if len(operations) > 1 or not metrics:
        return None
    op = operations[0] if operations else "facts"
    if op == "peer_difference" and len(symbols) != 2:
        return None
    if op == "profit_revenue_ratio":
        if len(metrics) != 2:
            return None
        # The only supported ratio is profit / revenue, never the inverse.
        if re.search(PROFIT,q).start() > re.search(REVENUE,q).start():
            return None
        metrics = ["profit_owners"]
    if re.search(r"\bgrowth\b",q) and op not in ("qoq","yoy"):
        return None
    if re.search(r"\b(?:percent|percentage)\b",q) and op not in ("qoq","yoy","profit_revenue_ratio"):
        return None
    # Restrict date/company cross products to unambiguous single common scope.
    if len(symbols) > 1 and len(periods) > 1:
        date_spans = reporting_dates(q)
        issuer_spans = [p.search(q).span() for p in ISSUERS.values() if p.search(q)]
        # All issuer names must appear together, not interleaved with dates.
        if any(min(a for a,_ in issuer_spans) < a < max(b for _,b in issuer_spans)
               for a,_,_ in date_spans):
            return None
        if not (explicit_range(q) or re.search(r"\b(?:eight|8) quarters?\b",q)):
            return None
    # Multi-metric requests require an explicit conjunction and a common scope.
    if len(metrics) > 1 and (len(periods) > 1 or not re.search(r"\band\b",q)):
        return None
    if len(metrics) > 1 and len(symbols) > 1:
        # Avoid binding different metrics to different issuer names.
        first, last = sorted(p.search(q).start() for p in ISSUERS.values() if p.search(q))
        if any(first < re.search(pattern,q).start() < last for pattern in (PROFIT, REVENUE)):
            return None
    residual = q
    # Remove day-first dates as one span; date extraction already validated exact days.
    residual = re.sub(r"\b\d{1,2}[ ,]+(?=(?:"+ "|".join(("march","mar","june","jun","september","sep","sept","december","dec"))+r")\b)", "", residual)
    for pat in (ISO_PAT, MONTH_PAT, FISCAL_PAT, *ISSUERS.values(), PROFIT, REVENUE, QOQ, YOY, RATIO, PEER, PUBLIC):
        residual = re.sub(pat, " ", residual)
    if re.search(r"[^a-z0-9\s.,?!'’\-]",residual):
        return None
    if set(re.findall(r"[a-z0-9]+",residual)) - FILLER:
        return None
    return {"tasks":[{"symbols":symbols,"periods":periods,"operation":op,"metric":m}
                     for m in metrics]}


def equivalent(a,b):
    def keys(plan):
        return sorted((t["operation"],t["metric"],
                       tuple(t["symbols"] if t["operation"]=="peer_difference" else sorted(t["symbols"])),
                       tuple(sorted(t["periods"]))) for t in plan["tasks"])
    return keys(a)==keys(b)


class OfflinePlanner:
    provenance = {"provider":"offline","model":VERSION}

    def plan(self, question):
        result = intent(question)
        return {"status":"planned","tasks":result["tasks"]} if result else {"status":"clarify","tasks":[]}
