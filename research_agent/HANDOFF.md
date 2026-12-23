# Financial research agent handoff · 24 December 2026

## Status

Phase 0 specifications were merged into main. Phase 1A starts from 2adab9e73359bab95a0dd124ef9c38d14d44a895. This branch adds a local offline ingestion/verification pilot. All changes are inside research_agent. The predictor, weights, scheduler, ranking and prospective evaluation are untouched.

- **Implemented:** two issuer-specific table extractors using PDF geometry, scope/period/unit/parent checks, profit reconciliation, bounded subprocess, hash deduplication, append-only SQLite, optional authorized private raw retention, exact-hash review, time-gated read-only compare, conflict and gap reporting, JSON Schema validation and Markdown output. All public publication times remain unknown.
- **Verified:** independent source reviews and architect page inspection established the four reference values in [pilot-source-review.md](docs/pilot-source-review.md). Independent code review identified arbitrary historical receipt, ambiguous cells, non-atomic initialization and catalogue privacy issues. Fixed these. 16 unittest methods passed (including malformed-layout subcases). A synthetic CLI ingestion→review→compare check passed; public mode abstained. No API charges or model training.
- **Blocked:** direct retrieval of both PDFs returned HTTP 403 in the execution environment. Authentic file hashes, real PDF parser execution, real database review/queries and real idempotency remain unverified. Do not infer accuracy on real financial files from synthetic tests. Do not promote this phase until authentic authorized originals pass.
- **Limitations:** fixed geometry, trusted operator input only, no OS sandbox, no automatic proof of origin/rights, no OCR, no calculation tools beyond deterministic cell parsing/reconciliation, no release timestamp or correction precedence, no full-corpus manifest or dependency lock. Revocation masks data; raw erasure requires authorized local rebuild. Source reviews are development only.

## Next work

| Priority | Task | Model and effort | Gate |
| --- | --- | --- | --- |
| Mandatory | Finish Phase 1A authentic PDF test | GPT-6.2 Sol Medium | Authorized original TCS and INFY PDFs, four extracted cells, exact SHA/anchors, repeat imports, review and compare. See [runbook](docs/phase-1a.md) |
| Mandatory | Phase 1B | GPT-6.2 Sol Medium, High for persistent layout failures | Real corrections, publication evidence or observed-only policy, adversarial cases. Expand toward eight quarters after reliable pilot |
| Mandatory | Phases 2–3 | GPT-6.2 Sol High | Freeze development corpus, compare dense and sparse, deterministic calculation and time gates |
| Mandatory comparisons | Phases 4–6 | GPT-6.2 Sol High, Astra High for unresolved design/review | Controlled hybrid, reranking, bounded controller and verification ablations |
| Mandatory | Phases 7–8 | GPT-6.2 Sol Medium and Astra High for decisive evaluation | Seal benchmark, satisfy gates, isolated API/UI, Docker and rollback |
| Optional | Phases 9–10 | Astra High only if evidence warrants | Fine-tuning, multiple agents, MCP |

No benchmark results, trained model, production deployment or forecast changes. Phase 0 protocol remains applicable.
