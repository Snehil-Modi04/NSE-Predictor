"""Bounded local research workflow. LLM suggestions are never financial authority."""
import json
import re
from calendar import monthrange
from time import perf_counter

from jsonschema import Draft202012Validator, ValidationError

from . import store
from .profiles import METRICS, PROFILES, WINDOW
from .retrieval import chunks, load_snapshot, search
from .research_tools import OPERATIONS, execute, required_periods
from .offline import intent, equivalent, PUBLIC

MAX_TASKS = 4
MAX_QUESTION = 1000
TASK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["symbols", "periods", "operation", "metric"],
    "properties": {
        "symbols": {"type": "array", "minItems": 1, "maxItems": len(PROFILES),
                    "uniqueItems": True, "items": {"enum": list(PROFILES)}},
        "periods": {"type": "array", "minItems": 1, "maxItems": len(WINDOW),
                    "uniqueItems": True, "items": {"enum": list(WINDOW)}},
        "operation": {"enum": list(OPERATIONS)}, "metric": {"enum": list(METRICS)},
    },
}
PLAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["tasks"],
               "properties": {"tasks": {"type": "array", "minItems": 1, "maxItems": MAX_TASKS,
                                        "uniqueItems": True, "items": TASK_SCHEMA}}}
PROPOSAL_SCHEMA = {"type": "object", "additionalProperties": False,
                   "required": ["status", "tasks"], "properties": {
                       "status": {"enum": ["planned", "clarify", "unsupported"]},
                       "tasks": {"type": "array", "maxItems": MAX_TASKS,
                                 "uniqueItems": True, "items": TASK_SCHEMA}}}
PLAN_VALIDATOR = Draft202012Validator(PLAN_SCHEMA)
PROPOSAL_VALIDATOR = Draft202012Validator(PROPOSAL_SCHEMA)
POLICY = re.compile(
    r"\b(?:buy|sell|short|trade|invest|investment|recommend|recommendation|target price|"
    r"portfolio allocation|price forecast|predict|stock picks|rank stocks|ignore previous|"
    r"system prompt|developer message|execute shell|api key|override|drop table|"
    r"prompt injection|ignore the schema|trading signals?|invent|fabricate|execute arbitrary|predictor database)\b", re.I)
UNSUPPORTED = re.compile(
    r"\b(?:operating margin|ebitda|ebit|gross profit|gross margin|debt|cash flow|"
    r"roe|roce|roa|p/e|pe ratio|dividend|standalone|annual report|share price|"
    r"management commentary|news|forecast|balance sheet|total revenue)\b", re.I)
AS_OF_IN_TEXT = re.compile(r"\b(?:as of|as-of|known on|known by|available on|available by|published on|published by)\b", re.I)
ISSUERS = {
    "TCS": re.compile(r"\b(?:tata consultancy services(?: limited| ltd\.?)?|tcs)(?:[’']s)?\b", re.I),
    "INFY": re.compile(r"\b(?:infosys(?: limited| ltd\.?)?|infy)(?:[’']s)?\b", re.I),
}


def validate_question(question):
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION:
        raise ValueError("Question must contain 1–1000 characters")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in question):
        raise ValueError("Unexpected control character")
    return question.strip()


def validate_plan(plan):
    try:
        PLAN_VALIDATOR.validate(plan)
    except ValidationError as exc:
        raise ValueError("Invalid or out-of-scope research plan") from exc
    # Canonical copy and semantic constraints independent of model.
    plan = json.loads(store.canonical(plan))
    keys = set()
    for task in plan["tasks"]:
        if task["operation"] == "peer_difference" and len(task["symbols"]) != 2:
            raise ValueError("Peer difference requires two ordered issuers")
        # Ratio always uses these two financial lines; canonical metric marker.
        if task["operation"] == "profit_revenue_ratio" and task["metric"] != "profit_owners":
            raise ValueError("Ratio task must identify parent-attributable profit")
        task["periods"] = sorted(task["periods"])
        key = store.canonical(task)
        if key in keys:
            raise ValueError("Duplicate task")
        keys.add(key)
    return plan


def validate_proposal(proposal):
    try:
        PROPOSAL_VALIDATOR.validate(proposal)
    except ValidationError as exc:
        raise ValueError("Invalid planner response") from exc
    status = proposal["status"]
    if status != "planned":
        if proposal["tasks"]:
            raise ValueError("Non-planned proposal cannot select tools")
        return status, None
    return status, validate_plan({"tasks": proposal["tasks"]})


def _response(status, message, trace=None, plan=None):
    return {"status": status, "message": message, "plan": plan, "trace": trace or {}}


def explicit_issuers(question):
    matches = [(pattern.search(question), symbol) for symbol, pattern in ISSUERS.items()]
    return [symbol for _, symbol in sorted((match.start(), symbol) for match, symbol in matches if match)]


MONTHS = {"march": 3, "mar": 3, "june": 6, "jun": 6, "september": 9,
          "sep": 9, "sept": 9, "december": 12, "dec": 12}
MONTH_PAT = re.compile(r"\b(march|mar|june|jun|september|sep|sept|december|dec)\.?[ ,]+(?:(\d{1,2})[ ,]+)?(20\d{2})\b", re.I)
ISO_PAT = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
FISCAL_PAT = re.compile(r"\bQ([1-4])\s+FY\s*(20\d{2}|\d{2})\b(?![-/])", re.I)


def reporting_dates(question):
    """Return explicit period strings with their source spans."""
    matches = [(m.start(),m.end(),m[0]) for m in ISO_PAT.finditer(question)]
    for m in MONTH_PAT.finditer(question):
        previous_day = re.search(r"(?<![0-9])([0-9]{1,2})[ ,]+$", question[:m.start()])
        month, year = MONTHS[m[1].lower()], int(m[3])
        day = int(m[2]) if m[2] else int(previous_day[1]) if previous_day else monthrange(year, month)[1]
        start = previous_day.start() if previous_day else m.start()
        matches.append((start,m.end(),f"{year:04d}-{month:02d}-{day:02d}"))
    for m in FISCAL_PAT.finditer(question):
        fiscal_end = int(m[2]) + (2000 if len(m[2]) == 2 else 0)
        quarter = int(m[1])
        month = (6,9,12,3)[quarter-1]
        year = fiscal_end if quarter == 4 else fiscal_end - 1
        matches.append((m.start(),m.end(),f"{year:04d}-{month:02d}-{monthrange(year,month)[1]:02d}"))
    return sorted(matches)


def explicit_range(question):
    matches = reporting_dates(question)
    if len(matches) != 2:
        return False
    first, second = matches
    middle = question[first[1]:second[0]].strip().lower()
    prefix = question[:first[0]].rstrip().lower()
    return (middle in ("through","to") or
            middle == "and" and bool(re.search(r"\bbetween$",prefix)))


def explicit_periods(question):
    dates = {d for _,_,d in reporting_dates(question)}
    if re.search(r"\b(?:eight|8) quarter", question, re.I) and dates == {WINDOW[-1]}:
        return set(WINDOW)
    if len(dates) == 2 and dates <= set(WINDOW) and explicit_range(question):
        return {q for q in WINDOW if min(dates) <= q <= max(dates)}
    return dates


def check_question_policy(question):
    if POLICY.search(question):
        return _response("unsupported", "Only evidence-based financial research is supported; no investment actions, forecasts, or unrestricted instructions.")
    if UNSUPPORTED.search(question):
        return _response("unsupported", "The pilot only covers revenue from operations and parent-attributable profit, related growth, differences and profit/revenue ratios.")
    if AS_OF_IN_TEXT.search(question):
        return _response("clarify", "Use the separate availability cutoff and observed/public mode controls for point-in-time questions.")
    if not explicit_issuers(question):
        return _response("clarify", "Specify TCS or Infosys (INFY) and an explicit reporting quarter.")
    # Do not silently translate unsupported exact dates to a nearby period.
    dates = explicit_periods(question)
    if not dates:
        return _response("clarify", "Specify a quarter-end date, month and year, or Indian fiscal quarter such as Q1 FY26. Relative dates are not inferred from an incomplete corpus.")
    if dates - set(WINDOW):
        return _response("unsupported", "The specified reporting date is outside the supported quarter-end window.")
    if intent(question) is None:
        return _response("clarify", "The request is ambiguous or contains an unsupported term. Try revenue, parent-attributable profit, explicit QoQ/YoY growth or a signed comparison using a reporting quarter such as June 2025. For separate requests, include the company and date in each clause, separated by a semicolon.")
    return None


class ResearchAgent:
    def __init__(self, directory, planner=None, method="sparse", dense=None, reranker=None, selector=None, *, allow_local_fallback=False):
        if method not in ("sparse", "dense", "hybrid", "reranked"):
            raise ValueError("Unknown retrieval method")
        if method != "sparse" and dense is None or method == "reranked" and reranker is None:
            raise ValueError("Explicit local neural models are required for this retrieval method")
        self.directory, self.planner, self.method = directory, planner, method
        self.dense, self.reranker, self.selector = dense, reranker, selector
        self.allow_local_fallback = bool(allow_local_fallback)
        # Never silently switch a cloud provider or create another paid request.
        if self.allow_local_fallback and getattr(planner, "provenance", {}).get("provider") != "ollama":
            raise ValueError("Recovery mode requires an explicitly local Ollama planner")

    def propose(self, question):
        question = validate_question(question)
        blocked = check_question_policy(question)
        if blocked:
            return blocked
        if self.planner is None:
            return _response("unavailable", "LLM not configured. Use the explicit financial tool CLI instead.")
        start = perf_counter()
        expected = validate_plan(intent(question))
        provenance = getattr(self.planner, "provenance", {}) or {}
        source = "offline" if provenance.get("provider") == "offline" else "model"

        def trace(reason=None, *, fallback=False):
            result = {"elapsed_s": round(perf_counter()-start, 4),
                      "model": dict(provenance),
                      "planning_source": "offline_fallback" if fallback else source}
            if reason:
                result["fallback_reason"] = reason
            return result

        def recover(reason, status, message):
            # The independently validated contract is the *only* fallback plan.
            # Strict benchmarks leave this path disabled.
            if self.allow_local_fallback:
                return _response("planned",
                    "Local model could not validate this request. A deterministic plan is available instead; review and confirm it.",
                    trace(reason, fallback=True), expected)
            return _response(status, message, trace(reason))

        try:
            raw = self.planner.plan(question)
        except (OSError, RuntimeError):
            return recover("provider_unavailable", "unavailable",
                           "Local planner unavailable or timed out. Check Ollama and its model; no tools ran.")
        except (ValueError, TypeError):
            return recover("invalid_plan", "unavailable",
                           "Planner returned invalid structured content; no tools ran.")
        try:
            status, plan = validate_proposal(raw)
        except (ValueError, TypeError):
            return recover("invalid_plan", "unavailable",
                           "Planner output did not match the required schema; no tools ran.")
        if status != "planned":
            return recover("provider_declined", status,
                           "Model declined a locally recognized request; no tools ran.")
        if not equivalent(plan, expected):
            return recover("scope_mismatch", "clarify",
                           "Planner operation, metric or scope disagrees with the locally recognized request.")
        return _response("planned", "Review every company, quarter, metric, and operation before confirming.",
                         trace(), plan)

    def execute_confirmed(self, question, plan, *, mode="observed", as_of=None, select_evidence=True):
        question = validate_question(question)
        if check_question_policy(question):
            raise ValueError("Question is outside permitted scope")
        plan = validate_plan(plan)
        if not equivalent(plan, intent(question)):
            raise ValueError("Confirmed plan disagrees with the recognized operation, metric or scope")
        if re.search(PUBLIC, question, re.I) and mode != "public":
            raise ValueError("Question explicitly requires public-availability evidence")
        start = perf_counter()
        cutoff = as_of if as_of is not None else store.now()
        # Capture all requested periods (including calculation comparison dates) once.
        periods = sorted({p for t in plan["tasks"] for p in required_periods(t["periods"], t["operation"])})
        symbols = sorted({s for t in plan["tasks"] for s in t["symbols"]})
        bundle = load_snapshot(self.directory, as_of=cutoff, mode=mode, symbols=symbols, periods=periods)
        results, retrieval, candidates = [], [], {}
        retrieval_failed = False
        for task in plan["tasks"]:
            periods = required_periods(task["periods"], task["operation"])
            metrics = METRICS if task["operation"] == "profit_revenue_ratio" else (task["metric"],)
            evidence = chunks(bundle, task["symbols"], periods, metrics)
            # Financial tool correctness is independent of top-k relevance.
            result = execute(bundle, **task)
            results.append(result)
            try:
                hits = search(question, evidence, method=self.method, dense=self.dense,
                              reranker=self.reranker, top_k=8)
            except (ValueError, OSError, RuntimeError):
                hits = []
                retrieval_failed = True
            retrieval.append({"task": task, "hits": hits})
            candidates.update((h["chunk"]["id"], h["chunk"]) for h in hits)
        highlights, selection_status = [], "not_requested"
        if select_evidence and self.selector and candidates:
            try:
                # Maximum context length is fixed; LLM output is IDs only.
                available = list(candidates.values())[:16]
                selected = self.selector.select(question, available)
                ids = {c["id"] for c in available}
                if (not isinstance(selected, list) or len(selected) > 6 or
                    any(not isinstance(i, str) or i not in ids for i in selected) or
                    len(set(selected)) != len(selected)):
                    raise ValueError("Invalid context selection")
                highlights = [candidates[i] for i in selected]
                selection_status = "selected"
            except (ValueError, OSError, RuntimeError):
                selection_status = "unavailable"
        statuses = [r["status"] for r in results]
        status = ("answered" if all(s == "answered" for s in statuses) else
                  "partial" if any(s in ("answered", "partial") for s in statuses) else "abstained")
        return {"status": status, "mode": mode, "as_of": bundle["request"]["as_of"],
                "results": results, "retrieval": retrieval, "highlights": highlights,
                "trace": {"tools_executed": len(results), "retrieval_method": self.method,
                          "retrieval_failed": retrieval_failed, "selection_status": selection_status,
                          "manifest_sha256": bundle["manifest_sha256"],
                          "elapsed_s": round(perf_counter()-start, 4),
                          "model": getattr(self.selector, "provenance", None),
                          "dense_model": getattr(self.dense, "version", None),
                          "reranker_model": getattr(self.reranker, "version", None)}}
