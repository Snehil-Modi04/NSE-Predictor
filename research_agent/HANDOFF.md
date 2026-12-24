# Financial research agent handoff · 24 December 2026

## Phase 1A status

Phase 0 specifications were merged into main. Phase 1A starts from 2adab9e73359bab95a0dd124ef9c38d14d44a895. This branch adds a local offline ingestion/verification pilot, now validated on both supplied June 2025 PDFs. All changes are inside research_agent. The predictor, weights, scheduler, ranking and prospective evaluation are untouched.

- **Implemented:** two issuer-specific table extractors using PDF geometry, scope/period/unit/parent checks, profit reconciliation, bounded subprocess, hash deduplication, append-only SQLite, optional authorized private raw retention, exact-hash review, time-gated read-only compare, conflict and gap reporting, JSON Schema validation and Markdown output. All public publication times remain unknown.
- **Verified:** independent source reviews and architect page inspection established the four reference values in [pilot-source-review.md](docs/pilot-source-review.md). Independent code review identified arbitrary historical receipt, ambiguous cells, non-atomic initialization and catalogue privacy issues. Fixed these. 16 unittest methods passed (including malformed-layout subcases). A synthetic CLI ingestion→review→compare check passed; public mode abstained. No API charges or model training.
- **Phase 1A acceptance passed:** direct downloads originally returned HTTP 403; both user-supplied PDFs subsequently passed the exact-file test. Independent reviewers used pdftotext and verified SHA-256, scope, period, units, pages and amounts. PDFPlumber extracted the four reference cells correctly with no changes to parser code. Real CLI repeat imports preserved receipt and candidate records; review, cutoff filtering, schema validation, page links, public-mode abstention and no-retained-byte checks passed. 17/17 test methods passed (16 synthetic and one exact-file integration, 8.645 s). Test catalogue/attestations were temporary. See [source checks](docs/pilot-source-review.md) and [runbook](docs/phase-1a.md). No verified exact-version public dissemination timestamps or automatic source authenticity; the user must complete operator review for a production local catalogue.
- **Limitations:** fixed geometry, trusted operator input only, no OS sandbox, no automatic proof of origin/rights, no OCR, no calculation tools beyond deterministic cell parsing/reconciliation, no release timestamp or correction precedence, no full-corpus manifest or dependency lock. Revocation masks data; raw erasure requires authorized local rebuild. Source reviews are development only.

## Phase 1B status

Based on the unmerged Phase 1A branch fda0a43c1b4cefc8b547e1377ec49b772c3b6b75. Independent financial reviewers verified six additional comparative cells in the same uploaded binaries. The exact files yielded all 10 verified cells (five issuer-quarter pairs across three distinct dates), out of 32 slots in the fixed eight-quarter window ending June 2025. 22 gaps remain. Annual and cumulative columns are excluded even if the period end matches.

- Extended parser, configurable reviewed issuer layouts, append-only composite period keys, explicit coverage-sensitive dedup, exact-file reviews and eight-quarter reporting. Existing Phase 1A primary-only records remain readable. For broader coverage of an already registered PDF use a separate private catalogue; do not overwrite earlier receipt or review.
- Corrections use explicit predecessor ID and a separately supplied, hash-bound operator-reviewed official notice. Only activate after review; preserve branching conflicts and prevent fallback to superseded evidence on revocation. No genuine correction notice supplied; these tests are synthetic. Exact public release time remains unknown. Observed-only is the accepted pilot policy.
- Independent review identified weak correction evidence binding, stale re-imports and concurrent cutoff replay. Addressed with hash and coverage binding, exact payload/version checks and directory-lock serialization. Lock coordinates supported CLI operations on Linux/Mac; direct SQL and clock changes are outside guarantees.
- Final test run 25/25 passed in 11.530 seconds (two real-PDF integration tests and 23 synthetic methods). Source templates, [runbook](docs/phase-1b.md) and reproducible tests included. There is no aggregate accuracy estimate, trained model or production catalogue installation. No source PDF or predictor change.

## Next work

| Priority | Task | Model and effort | Gate |
| --- | --- | --- | --- |
| Mandatory | Complete Phase 1B corpus coverage | GPT-6.2 Sol Medium, High if a new layout fails | Obtain FY25 Q2, Q3, Q4 authorized consolidated results for each issuer, verify exact bytes and profile, resolve remaining 22 cells with independent checks; keep gaps if missing. Test actual correction notice when available. |
| Mandatory | Phases 2–3 | GPT-6.2 Sol High | Freeze development corpus, compare dense and sparse retrieval, deterministic calculation and time gates |
| Mandatory comparisons | Phases 4–6 | GPT-6.2 Sol High, Astra High for unresolved design/review | Controlled hybrid, reranking, bounded controller and verification ablations |
| Mandatory | Phases 7–8 | GPT-6.2 Sol Medium and Astra High for decisive evaluation | Seal benchmark, satisfy gates, isolated API/UI, Docker and rollback |
| Optional | Phases 9–10 | Astra High only if evidence warrants | Fine-tuning, multiple agents, MCP |

Core ingestion and correction mechanics validated. Full requested corpus and real revision validation remain incomplete. Phase 0 protocol remains applicable.

## Accelerated portfolio v1 checkpoint (24 December 2026)

Separate branch research-agent-v1 based on main 652658a6398d423b098a0b41d068144c6215a932. Phase 1C draft PR #12 remains independent. See [v1 runbook](docs/v1.md). Implemented verified-cell chunking, scoped BM25, RRF, optional local transformer/FAISS and cross-encoder interfaces, closed Decimal tools, CLI. Independent retrieval reviewer confirmed snapshot filtering and no conflict/candidate indexing. 31/31 tests passed (14.858 seconds, including three real-PDF tests). Original corpus 10/32 slots. Actual transformers, FAISS, model weights and LLM unavailable in this runtime; adapter branches tested with mocks only. No measured comparative quality, LLM planner, UI, or complete application yet. No predictor or new source data changed.

Resume with GPT-6.2 Sol High for bounded LLM planner, verification, real inference and small evaluation design. Ask whether the user prefers free local LLM or a separately budgeted API; never request a key in chat. Then Sol Medium/Instant for API/UI and documentation. Keep all future work on research-agent-v1, preserve original architecture and Phase 1C separately. Do not merge this checkpoint as a completed agent.
