"""Accounting metrics. Missing or inappropriate denominators remain missing."""
import numpy as np

def ratio(a,b):
    if a is None or b is None or not np.isfinite(a) or not np.isfinite(b) or b <= 0:
        return None
    return float(a/b)

def quality(row):
    g=row.get
    def sub(a,b):
        return None if a is None or b is None else a-b
    fcf=sub(g("operating_cash_flow"),g("capex"))
    owner=sub(g("operating_cash_flow"),g("maintenance_capex"))
    financial=g("sector") in ("Banks","Finance","Insurance")
    return dict(roe=ratio(g("net_income"),g("average_equity")),
                roic=None if financial else ratio(g("nopat"),g("average_invested_capital")),
                roce=None if financial else ratio(g("ebit"),g("average_capital_employed")),
                operating_margin=ratio(g("ebit"),g("revenue")),
                cash_conversion=ratio(g("operating_cash_flow"),g("net_income")),
                fcf=fcf,owner_earnings=owner,
                interest_coverage=None if financial else ratio(g("ebit"),g("interest_expense")),
                debt_equity=None if financial else ratio(g("debt"),g("equity")))
