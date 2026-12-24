"""Small, cutoff-filtered retrieval index over independently reviewed table cells.

The index is rebuilt per evidence snapshot. No unreviewed PDF text, conflict
candidates, secondary snapshots, future facts or benchmark labels are indexed.
"""
from collections import Counter
from dataclasses import dataclass, asdict
import math
import re

from . import store
from .profiles import WINDOW, PROFILES, METRICS

LABELS = {
    "revenue_operations": "Revenue from operations (operating revenue, sales)",
    "profit_owners": "Profit attributable to owners (parent-attributable net profit, earnings)",
}
NAMES = {"TCS": "Tata Consultancy Services", "INFY": "Infosys"}


@dataclass(frozen=True)
class Chunk:
    id: str
    symbol: str
    metric: str
    period: str
    text: str
    cell_id: str
    document_id: str
    source: str
    page: int
    sha256: str

    def to_dict(self):
        return asdict(self)


def load_snapshot(directory, *, as_of, mode, symbols, periods):
    if not symbols or len(set(symbols)) != len(symbols) or not set(symbols) <= set(PROFILES):
        raise ValueError("Explicit supported issuers required")
    if not periods or not set(periods) <= set(WINDOW) or len(set(periods)) != len(periods):
        raise ValueError("Explicit distinct supported quarter ends required")
    return store.compare(directory, as_of=as_of, mode=mode, quarter_ends=tuple(sorted(periods)))


def chunks(bundle, symbols, periods, metrics=METRICS):
    if not set(symbols) <= set(PROFILES) or not set(periods) <= set(WINDOW) or not set(metrics) <= set(METRICS):
        raise ValueError("Out-of-scope retrieval filter")
    cells = {c["id"]: c for c in bundle["cells"]}
    docs = {d["id"]: d for d in bundle["documents"]}
    result = []
    for fact in bundle["facts"]:
        cell = cells[fact["cell_id"]]
        doc = docs[cell["document_id"]]
        symbol, period, metric = doc["symbol"], fact["period_end"], fact["metric"]
        if symbol not in symbols or period not in periods or metric not in metrics:
            continue
        if (fact["scope"], fact["basis"], fact["duration"], fact["unit"]) != ("consolidated", "Ind_AS", "quarter", "INR_crore"):
            raise ValueError("Unexpected evidence scope or unit")
        text = (f"{symbol} {NAMES[symbol]} | Consolidated Ind AS | quarter ended {period} | "
                f"{LABELS[metric]} | {fact['value']} INR crore")
        result.append(Chunk(fact["id"], symbol, metric, period, text, cell["id"], doc["id"],
                            doc["source_url"], cell["page"], doc["sha256"]))
    return sorted(result, key=lambda c: c.id)


def tokenize(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def bm25(query, passages, k1=1.5, b=0.75):
    """Okapi BM25, positive-overlap candidates only; deterministic tie breaks."""
    if not passages:
        return []
    docs = [Counter(tokenize(p.text)) for p in passages]
    lengths = [sum(c.values()) for c in docs]
    avg = sum(lengths) / len(docs)
    if not avg:
        return []
    terms = sorted(set(tokenize(query)))
    idf = {t: math.log1p((len(docs) - sum(t in d for d in docs) + .5) /
                        (sum(t in d for d in docs) + .5)) for t in terms}
    scores = []
    for passage, freq, length in zip(passages, docs, lengths):
        score = sum(idf[t] * freq[t] * (k1+1) /
                    (freq[t] + k1*(1-b+b*length/avg)) for t in terms if freq[t])
        if score > 0:
            scores.append((passage.id, score))
    return sorted(scores, key=lambda item: (-item[1], item[0]))


def rrf(*rankings, k=60):
    scores = Counter()
    for ranking in rankings:
        if len({item[0] for item in ranking}) != len(ranking):
            raise ValueError("Duplicate ranking ID")
        for rank, (ident, _) in enumerate(ranking, 1):
            scores[ident] += 1 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def search(query, passages, *, method="sparse", dense=None, reranker=None, top_k=5, candidate_k=20):
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise ValueError("Query must contain 1–1000 characters")
    if method not in ("sparse", "dense", "hybrid", "reranked") or not 1 <= top_k <= candidate_k <= 50:
        raise ValueError("Invalid retrieval configuration")
    if method != "sparse" and dense is None:
        raise ValueError("Dense backend unavailable; explicitly select sparse or configure local model")
    if method == "reranked" and reranker is None:
        raise ValueError("Cross-encoder unavailable")
    if not passages:
        return []
    by_id = {p.id: p for p in passages}
    if len(by_id) != len(passages):
        raise ValueError("Duplicate evidence IDs")

    def validate(ranking):
        if len({i for i, _ in ranking}) != len(ranking) or any(i not in by_id or not math.isfinite(s) for i, s in ranking):
            raise ValueError("Invalid backend ranking")
        return sorted(ranking, key=lambda x: (-x[1], x[0]))

    sparse = bm25(query, passages)[:candidate_k] if method != "dense" else []
    semantic = validate(dense.rank(query, passages))[:candidate_k] if method != "sparse" else []
    ranking = sparse if method == "sparse" else semantic if method == "dense" else rrf(sparse, semantic)
    if method == "reranked":
        subset = [by_id[i] for i, _ in ranking[:candidate_k]]
        ranking = validate(reranker.rank(query, subset))
        if {i for i, _ in ranking} != {p.id for p in subset}:
            raise ValueError("Reranker must return exactly the fused candidate set")
    return [{"chunk": by_id[i].to_dict(), "score": score} for i, score in ranking[:top_k]]
