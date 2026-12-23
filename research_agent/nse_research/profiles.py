"""Narrow source profiles for the two reviewed June 2025 table layouts."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    symbol: str
    issuer_id: str
    url: str
    page: int
    issuer: str
    table: str
    parent: str
    owner: str
    # Normalized page x boundaries of the numeric columns.
    edges: tuple[float, ...]
    headers: tuple[str, ...]
    note_edge: float
    rights_id: str
    basis_page: int | None = None


PROFILES = {
    "TCS": Profile(
        "TCS", "tata-consultancy-services-ltd",
        "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q1/IND%20AS/Consolidated.pdf",
        2, "tata consultancy services limited",
        "consolidated interim statement of profit and loss",
        "profit for the period attributable to", "shareholders of the company",
        (.67, .79, .93),
        ("three months ended june 30 2025", "three months ended june 30 2024"),
        .61, "tcs-personal-local-v1", 8,
    ),
    "INFY": Profile(
        "INFY", "infosys-ltd",
        "https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q1/documents/q1-fy26-financial-results-auditorsreports.pdf",
        13, "infosys limited",
        "statement of consolidated audited results",
        "profit attributable to", "owners of the company",
        (.52, .609, .697, .786, .89),
        ("quarter ended june 30 2025 audited", "quarter ended march 31 2025 audited",
         "quarter ended june 30 2024 audited", "year ended march 31 2025 audited"),
        .52, "infosys-personal-local-v1",
    ),
}
PERIOD_START = "2025-04-01"
PERIOD_END = "2025-06-30"
METRICS = ("revenue_operations", "profit_owners")

# Only discrete-quarter columns are eligible. The INFY annual column is excluded.
QUARTER_COLUMNS = {"TCS": ("2025-06-30", "2024-06-30"),
                   "INFY": ("2025-06-30", "2025-03-31", "2024-06-30")}
WINDOW = ("2023-09-30", "2023-12-31", "2024-03-31", "2024-06-30",
          "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30")


def quarter_start(end):
    from datetime import date
    d = date.fromisoformat(end)
    if end not in WINDOW:
        raise ValueError("Unsupported quarter end")
    return date(d.year, d.month-2, 1).isoformat()


def quarter_columns(profile):
    """Only exact three-month/quarter headers in the chosen window are eligible."""
    import re
    from datetime import datetime
    out = []
    for j, header in enumerate(profile.headers):
        match = re.fullmatch(r"(three months|quarter|six months|nine months|twelve months|year) ended ([a-z]+ \d{1,2} \d{4})(?: (?:audited|unaudited))?", header)
        if not match:
            raise ValueError("Unrecognized reporting-period header")
        date = datetime.strptime(match[2], "%B %d %Y").date().isoformat()
        if match[1] in ("quarter","three months") and date in WINDOW:
            out.append((j,date))
    if not out or out[0][0]!=0 or len({q for _,q in out})!=len(out):
        raise ValueError("Primary or repeated discrete quarter invalid")
    return tuple(out)


def profile_spec(p):
    return dict(symbol=p.symbol,url=p.url,page=p.page,edges=list(p.edges),headers=list(p.headers),
                note_edge=p.note_edge,basis_page=p.basis_page)


def load_profile(spec):
    """Explicit operator-reviewed layout configuration for existing issuer families."""
    from dataclasses import replace
    from urllib.parse import urlsplit
    if not isinstance(spec,dict) or set(spec)!={"symbol","url","page","edges","headers","note_edge","basis_page"}:
        raise ValueError("Invalid profile fields")
    base = PROFILES[spec["symbol"]]
    url = urlsplit(spec["url"])
    host = "www.tcs.com" if base.symbol=="TCS" else "www.infosys.com"
    prefix = "/content/dam/tcs/" if base.symbol=="TCS" else "/investors/reports-filings/quarterly-results/"
    if (url.scheme!="https" or url.netloc!=host or not url.path.startswith(prefix)
        or not url.path.lower().endswith(".pdf") or url.query or url.fragment or len(spec["url"])>500):
        raise ValueError("Expected explicitly authorized official issuer PDF URL")
    page,basis=spec["page"],spec["basis_page"]
    if type(page) is not int or not 1<=page<=100 or (base.symbol=="TCS" and (type(basis) is not int or not 1<=basis<=100)) or (base.symbol=="INFY" and basis is not None):
        raise ValueError("Invalid page locator")
    edges,headers=spec["edges"],spec["headers"]
    if (not isinstance(edges,list) or not isinstance(headers,list) or not 2<=len(edges)<=9 or len(headers)!=len(edges)-1
        or any(type(x) not in (int,float) or not 0<x<=1 for x in edges)
        or any(b-a<.025 for a,b in zip(edges,edges[1:]))
        or type(spec["note_edge"]) not in (int,float) or not 0<spec["note_edge"]<=edges[0]
        or any(not isinstance(h,str) or len(h)>100 for h in headers)):
        raise ValueError("Invalid or overlapping profile geometry")
    profile=replace(base,url=spec["url"],page=page,edges=tuple(edges),headers=tuple(headers),
                    note_edge=spec["note_edge"],basis_page=basis)
    quarter_columns(profile)
    return profile
