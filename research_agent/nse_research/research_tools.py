"""Deterministic, closed financial tools; retrieved rankings never authorize values."""
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from datetime import date

from .profiles import PROFILES, WINDOW, METRICS
from .retrieval import chunks

OPERATIONS = ("facts", "profit_revenue_ratio", "qoq", "yoy", "peer_difference")


def _prior(period, months):
    end = date.fromisoformat(period)
    n = end.year * 12 + end.month - 1 - months
    y, m = divmod(n, 12)
    from calendar import monthrange
    return date(y, m+1, monthrange(y, m+1)[1]).isoformat()


def required_periods(periods, operation):
    if operation not in OPERATIONS or not periods or not set(periods) <= set(WINDOW):
        raise ValueError("Unsupported operation or periods")
    if operation in ("qoq", "yoy"):
        months = 3 if operation == "qoq" else 12
        return sorted(set(periods) | {_prior(p, months) for p in periods if _prior(p, months) in WINDOW})
    return sorted(set(periods))


def execute(bundle, *, symbols, periods, operation="facts", metric="revenue_operations"):
    if (operation not in OPERATIONS or metric not in METRICS or not symbols or not periods
            or len(set(symbols)) != len(symbols) or not set(symbols) <= set(PROFILES)
            or len(set(periods)) != len(periods) or not set(periods) <= set(WINDOW)):
        raise ValueError("Invalid financial tool arguments")
    if operation == "peer_difference" and len(symbols) != 2:
        raise ValueError("Peer difference requires exactly two ordered companies")
    evidence = chunks(bundle, symbols, required_periods(periods, operation))
    by_id = {f["id"]: f for f in bundle["facts"]}
    slots = {(c.symbol, c.period, c.metric): (c, Decimal(by_id[c.id]["value"])) for c in evidence}
    if len(slots) != len(evidence):
        raise ValueError("Ambiguous verified evidence")
    gaps = {(g["symbol"], g["period_end"], g["metric"]): g["reason"] for g in bundle["answer"]["gaps"]}
    rows = []

    def output(symbol, period, inputs, kind, formula, unit, fn):
        missing = [{"symbol": s, "period": p, "metric": m,
                    "reason": gaps.get((s, p, m), "outside_window" if p not in WINDOW else "missing")}
                   for s, p, m in inputs if (s,p,m) not in slots]
        sources = [slots[k][0].to_dict() for k in inputs if k in slots]
        values = [slots[k][1] for k in inputs if k in slots]
        result = {"symbol": symbol, "period": period, "operation": kind, "metric": "profit_revenue_ratio" if kind == "profit_revenue_ratio" else metric,
                  "formula": formula, "unit": unit, "sources": sources,
                  "inputs": [{"symbol": s, "period": p, "metric": m, "value": str(slots[(s,p,m)][1])}
                             for s,p,m in inputs if (s,p,m) in slots],
                  "gaps": missing, "value": None, "status": "missing" if missing else "answered"}
        if not missing:
            with localcontext() as ctx:
                ctx.prec = 40
                try:
                    value = fn(*values)
                    if not value.is_finite():
                        raise ValueError("Non-finite calculation")
                    result["value"] = str(value if kind == "facts" else value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))
                except (ZeroDivisionError, ValueError):
                    result["status"] = "undefined"
        rows.append(result)

    def ratio(numerator, denominator):
        if denominator <= 0:
            raise ZeroDivisionError("Nonpositive base")
        return 100 * numerator / denominator

    for period in sorted(periods):
        if operation == "peer_difference":
            output(" - ".join(symbols), period, [(s, period, metric) for s in symbols], operation,
                   "first company minus second company", "INR_crore", lambda a,b: a-b)
            continue
        for symbol in symbols:
            if operation == "facts":
                output(symbol, period, [(symbol,period,metric)], operation, "reported value", "INR_crore", lambda a: a)
            elif operation == "profit_revenue_ratio":
                output(symbol, period, [(symbol,period,"profit_owners"), (symbol,period,"revenue_operations")],
                       operation, "100 × parent-attributable profit / revenue from operations (not operating margin)",
                       "percent", ratio)
            else:
                prior = _prior(period, 3 if operation == "qoq" else 12)
                output(symbol, period, [(symbol,period,metric), (symbol,prior,metric)], operation,
                       "100 × (current - prior) / prior", "percent", lambda a,b: ratio(a-b,b))
    count = sum(r["status"] == "answered" for r in rows)
    return {"status": "answered" if count == len(rows) else "partial" if count else "abstained",
            "operation": operation, "as_of": bundle["request"]["as_of"], "mode": bundle["request"]["mode"],
            "manifest_sha256": bundle["manifest_sha256"], "rows": rows}
