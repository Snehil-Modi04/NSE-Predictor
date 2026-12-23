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
