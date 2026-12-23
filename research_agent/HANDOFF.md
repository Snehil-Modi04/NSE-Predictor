# Financial research agent handoff · 24 December 2026

## Status

Phase 0 specifications were merged into main. Phase 1A starts from 2adab9e73359bab95a0dd124ef9c38d14d44a895. This branch adds a local offline ingestion/verification pilot, now validated on both supplied June 2025 PDFs. All changes are inside research_agent. The predictor, weights, scheduler, ranking and prospective evaluation are untouched.

- **Implemented:** two issuer-specific table extractors using PDF geometry, scope/period/unit/parent checks, profit reconciliation, bounded subprocess, hash deduplication, append-only SQLite, optional authorized private raw retention, exact-hash review, time-gated read-only compare, conflict and gap reporting, JSON Schema validation and Markdown output. All public publication times remain unknown.
- **Verified:** independent source reviews and architect page inspection established the four reference values in [pilot-source-review.md](docs/pilot-source-review.md). Independent code review identified arbitrary historical receipt, ambiguous cells, non-atomic initialization and catalogue privacy issues. Fixed these. 16 unittest methods passed (including malformed-layout subcases). A synthetic CLI ingestion→review→compare check passed; public mode abstained. No API charges or model training.
- **Phase 1A acceptance passed:** direct downloads originally returned HTTP 403; both user-supplied PDFs subsequently passed the exact-file test. Independent reviewers used pdftotext and verified SHA-256, scope, period, units, pages and amounts. PDFPlumber extracted the four reference cells correctly with no changes to parser code. Real CLI repeat imports preserved receipt and candidate records; review, cutoff filtering, schema validation, page links, public-mode abstention and no-retained-byte checks passed. 17/17 test methods passed (16 synthetic and one exact-file integration, 8.645 s). Test catalogue/attestations were temporary. See [source checks](docs/pilot-source-review.md) and [runbook](docs/phase-1a.md). No verified exact-version public dissemination timestamps or automatic source authenticity; the user must complete operator review for a production local catalogue.
- **Limitations:** fixed geometry, trusted operator input only, no OS sandbox, no automatic proof of origin/rights, no OCR, no calculation tools beyond deterministic cell parsing/reconciliation, no release timestamp or correction precedence, no full-corpus manifest or dependency lock. Revocation masks data; raw erasure requires authorized local rebuild. Source reviews are development only.

## Next work

| Priority | Task | Model and effort | Gate |
| --- | --- | --- | --- |
| Mandatory | Phase 1B | GPT-6.2 Sol Medium, High for persistent layout failures | Real corrections, publication evidence or observed-only policy, adversarial cases. Expand toward eight quarters after reliable pilot |
| Mandatory | Phases 2–3 | GPT-6.2 Sol High | Freeze development corpus, compare dense and sparse, deterministic calculation and time gates |
| Mandatory comparisons | Phases 4–6 | GPT-6.2 Sol High, Astra High for unresolved design/review | Controlled hybrid, reranking, bounded controller and verification ablations |
| Mandatory | Phases 7–8 | GPT-6.2 Sol Medium and Astra High for decisive evaluation | Seal benchmark, satisfy gates, isolated API/UI, Docker and rollback |
| Optional | Phases 9–10 | Astra High only if evidence warrants | Fine-tuning, multiple agents, MCP |

Phase 1A is complete for its narrow local validation scope. No benchmark results, trained model, production deployment or forecast changes. Phase 0 protocol remains applicable.
