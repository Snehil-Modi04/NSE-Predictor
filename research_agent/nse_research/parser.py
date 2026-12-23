"""Fail-closed extraction for two reviewed layouts. No network or PDF execution."""
import io
import re
from dataclasses import dataclass
from decimal import Decimal
from importlib.metadata import version

import pdfplumber

from .profiles import Profile, quarter_columns, PERIOD_END

MAX_BYTES = 30 * 1024 * 1024
MAX_PAGES = 100
PARSER_VERSION = "pilot1b-pdfplumber-" + version("pdfplumber")


class ExtractionError(ValueError):
    pass


def normalized(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def number(text: str) -> str:
    """Accept signed integer crore values with consistent digit grouping."""
    if not re.fullmatch(r"(?:-?\d+|-?\d{1,3}(?:,\d{3})+|-?\d{1,2}(?:,\d{2})+,\d{3}|\(\d+\)|\(\d{1,3}(?:,\d{3})+\)|\(\d{1,2}(?:,\d{2})+,\d{3}\))", text):
        raise ExtractionError("Ambiguous or non-integer amount")
    value = "-" + text[1:-1] if text.startswith("(") else text
    n = Decimal(value.replace(",", ""))
    return format(n if n else Decimal(0), "f")


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass(frozen=True)
class Line:
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def y(self) -> float:
        return sum((w.top + w.bottom) / 2 for w in self.words) / len(self.words)

    def region(self, left: float, right: float, width: float) -> tuple[Word, ...]:
        return tuple(w for w in self.words if left * width <= (w.x0 + w.x1) / 2 < right * width)


def lines_from_page(page) -> list[Line]:
    raw = page.extract_words(x_tolerance=1.5, y_tolerance=2, use_text_flow=False)
    if len(raw) > 20000:
        raise ExtractionError("Excessive page complexity")
    words = sorted((Word(w["text"], w["x0"], w["x1"], w["top"], w["bottom"]) for w in raw),
                   key=lambda w: ((w.top + w.bottom) / 2, w.x0))
    groups: list[list[Word]] = []
    for w in words:
        if not groups or abs((w.top + w.bottom) / 2 - (groups[-1][0].top + groups[-1][0].bottom) / 2) > 2.5:
            groups.append([])
        groups[-1].append(w)
    return [Line(tuple(sorted(g, key=lambda w: w.x0))) for g in groups]


def joined(words) -> str:
    return " ".join(w.text for w in words)


def extract_table(lines: list[Line], width: float, p: Profile, *, basis_verified: bool = False, include_comparatives: bool = False) -> list[dict]:
    page_text = " ".join(line.text for line in lines)
    text = normalized(page_text)
    if p.issuer not in text or p.table not in text:
        raise ExtractionError("Expected issuer and consolidated table title absent")
    if p.symbol == "INFY" and "ind as" not in text:
        raise ExtractionError("Accounting basis not established")
    if p.symbol == "TCS" and not basis_verified:
        raise ExtractionError("Accounting basis not established")

    def label(line):
        return normalized(joined(line.region(0, p.note_edge, width)))

    revenues = [i for i, line in enumerate(lines) if label(line) == "revenue from operations"]
    if len(revenues) != 1:
        raise ExtractionError("Revenue row missing or ambiguous")
    rev = revenues[0]
    # Read header from page geometry, excluding numeric rows, checking duration and date.
    header_lines = lines[max(0, rev - 10):rev]
    header_text = " ".join(line.text for line in header_lines)
    # Some source fonts encode the rupee glyph as a backtick in the source text.
    if not re.search(r"(?:₹|INR|Rs\.?|\x60)\s*crore\b", header_text, re.I):
        raise ExtractionError("INR crore unit not confirmed")
    columns = list(zip(p.edges, p.edges[1:]))
    raw_headers = []
    for (lo, hi), expected in zip(columns, p.headers):
        elements = [joined(line.region(lo, hi, width)) for line in header_lines]
        header = " ".join(e for e in elements if e)
        norm = normalized(header)
        start = r"(?:three months|quarter|six months|nine months|twelve months|year) ended"
        matches = list(re.finditer(start, norm))
        if len(matches) != 1 or norm[matches[0].start():] != expected:
            raise ExtractionError("Column dates/durations differ from reviewed layout")
        raw_headers.append(expected)

    parents = [i for i, line in enumerate(lines) if label(line) == p.parent]
    if len(parents) != 1:
        raise ExtractionError("Expected profit parent missing or ambiguous")
    idx = parents[0] + 1
    if idx >= len(lines) or label(lines[idx]) != p.owner:
        raise ExtractionError("Owner profit row does not immediately follow required parent")
    if idx + 1 >= len(lines) or label(lines[idx + 1]) != "non controlling interests":
        raise ExtractionError("Non-controlling interest row missing")

    def amounts(line):
        values = []
        for lo, hi in columns:
            words = line.region(lo, hi, width)
            if len(words) != 1 or any(w.x0 < lo * width - 3 or w.x1 > hi * width + 3 for w in words):
                raise ExtractionError("Missing or overlapping numeric cells")
            token = joined(words).replace(" ", "")
            values.append((token, number(token), words))
        return values

    totals = [line for line in lines[:parents[0]] if label(line) == "profit for the period"]
    if len(totals) != 1:
        raise ExtractionError("Profit total missing or ambiguous")
    owners, minorities, total = amounts(lines[idx]), amounts(lines[idx+1]), amounts(totals[0])
    revenues = amounts(lines[rev])
    def cell(metric, line, parent, values, j, period):
        token, value, words = values[j]
        record = dict(metric=metric, page=p.page, table=p.table, parent=parent,
                    row=label(line), column=raw_headers[j], value=value,
                    raw_value=token, raw_unit="INR_crore", unit="INR_crore",
                    bbox=[round(v, 3) for v in (min(w.x0 for w in words), min(w.top for w in words),
                                               max(w.x1 for w in words), max(w.bottom for w in words))])
        if include_comparatives or period != PERIOD_END:
            record["period_end"] = period
        return record
    out = []
    for j, period in (quarter_columns(p) if include_comparatives else quarter_columns(p)[:1]):
        if Decimal(owners[j][1]) + Decimal(minorities[j][1]) != Decimal(total[j][1]):
            raise ExtractionError("Profit attribution does not reconcile")
        out += [cell("revenue_operations", lines[rev], "income statement", revenues, j, period),
                cell("profit_owners", lines[idx], p.parent, owners, j, period)]
    return out


def extract_pdf(raw: bytes, profile: Profile, *, include_comparatives=False) -> list[dict]:
    if not raw or len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ExtractionError("Invalid or oversized PDF")
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            if not profile.page <= len(pdf.pages) <= MAX_PAGES:
                raise ExtractionError("Unexpected page count")
            basis_verified = False
            if profile.basis_page:
                # TCS accounting policy can span several early notes pages.
                for page in pdf.pages[profile.basis_page - 1: min(profile.basis_page + 4, len(pdf.pages))]:
                    note = normalized(page.extract_text() or "")
                    if "indian accounting standards" in note and "ind as" in note:
                        basis_verified = True
                        break
            target = pdf.pages[profile.page - 1]
            return extract_table(lines_from_page(target), target.width, profile, basis_verified=basis_verified, include_comparatives=include_comparatives)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"PDF rejected ({type(exc).__name__})") from exc
