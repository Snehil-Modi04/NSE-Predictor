# Architecture decisions

Accepted for the first implementation against [NSE Predictor at 119fda3](https://github.com/Snehil-Modi04/NSE-Predictor/tree/119fda3f64aac3a3e7bc4e9519d55f9e8c18fce0). Revisit a decision with a recorded experiment, migration path and rollback. No runtime component is included in Phase 0.

## 1. Keep the predictor independent

The root ranking experiment measures five-session relative returns. The local Closebook application also makes three-session close projections and has a protected prospective evaluation. Their published metrics cannot measure research quality. The existing annual files have 6 and 9 data rows respectively across three issuers. They cannot supply eight quarters per issuer. The news archive supplies headlines with receipt times. It cannot substantiate a detailed financial statement.

Use a separate Python package and process under research_agent, a private data root outside the checkout, and its own dependency lock. No implicit imports or jobs on predictor startup. A future local FastAPI service serves a same-origin research page on a separate loopback port. A link from Closebook is deferred until safe to change that checkout. Disabling the service and removing its link is the rollback. The predictor has no dependency on agent availability.

## 2. Separate ingestion, facts and retrieval

| Future component | Input and output | Failure policy |
| --- | --- | --- |
| sources / ingest | Approved issuer or exchange files and metadata → immutable raw bytes, source records and ingestion ledger | Deny unknown rights or hosts. Quarantine broken files. Never replace a good snapshot with a partial run |
| parsing / accounting | Layout-aware text, tables and headings → page anchors, original cells, reviewed canonical facts | Preserve alternative readings. Exclude ambiguous cells from arithmetic |
| catalog / index | Versioned SQLite facts, evidence, FTS5 and optional vector snapshot | Publish atomically after integrity checks. Pin one manifest per run. Previous manifest remains usable |
| adapters | Optional sanitized predictor exports → separately labelled context | Missing export disables context only. See [boundary](boundary.md) |
| planner / tools | Validated scope, periods and intent → small typed plan, queries and Decimal results | Refuse unsupported scope. No arbitrary SQL, code, shell, URL or file tool |
| verifier / renderer | Claim records with dependency IDs → checked table, source drawer, formula and warnings | Remove unsupported claims. Return partial, conflict or abstention |
| evaluation / observability | Separate reference store and redacted traces → scores, time, cost and diagnostics | Keep prompts, documents, reference answers, credentials and private reasoning out of logs |

Start with a manual allowlist and PDF tables. Add NSE/BSE disclosures, annual reports and permitted call transcripts source by source after checking terms, timestamp semantics, layout and retention. A public URL alone does not grant bulk collection or redistribution rights. Retain a permissions ledger with source, permitted uses, verification date, expiry and reviewer. Support withdrawal and invalidate affected indexes and caches. No external API calls or GNews in the initial path.

## 3. Use a single bounded controller

1. Parse the request, authorize scope, fix the clock and snapshot. Clarify an ambiguous issuer or period. Refuse advice, trade actions and instructions to alter the predictor.
2. Split into issuer × period × metric cells. Resolve explicit dates first. Batch both issuers and all eight periods. Plan separate lookups for commentary or conflicts.
3. Fetch structured facts first. Search eligible narrative evidence for explanations or gaps. A second hop may use a verified disclosure ID or prior reporting period. Retrieved text cannot select tools.
4. Normalize and compute with typed operations. Compare only compatible facts. Compose proposed atomic claims with references.
5. Verify source eligibility, exact anchors, arithmetic, scope, temporal ordering and support for the wording. Allow one repair and recheck repaired claims. Render only surviving records. An attributed management explanation stays attributed. Temporal association alone cannot establish a cause or model input.

| Proposed tool | Allowed arguments within the immutable request scope | Returned object |
| --- | --- | --- |
| lookup_facts | issuer IDs, quarter ends, metric IDs | reviewed facts with source anchors and coverage gaps |
| search_evidence | bounded query, narrower filters, top k from 1 to 20 | ranked eligible passage or table IDs |
| open_evidence | up to 20 returned IDs | verified spans and metadata from the pinned snapshot |
| calculate | operation enum and ordered verified operand IDs, batched up to 64 operations | decimal results, rounding policy and operand links |
| forecast_context | single issuer and origin | whitelisted close snapshot or unavailable |

Use closed typed arguments, server-supplied authorization, cutoff and manifest. Validate both input and output. The verifier is mandatory and outside the model's control. Initial limits per request are six tool attempts including up to two transient retries, two retrieval hops, one replan, one final verification stage, two model calls maximum and a 30-second wall deadline. Reject a plan exceeding a limit. Retry transient reads only within remaining budget. Stop on a repeated plan, policy violation or exhausted evidence. Serve a labelled partial answer or abstain on timeout. Deterministic questions need no model call.

## 4. Scale when a comparison warrants it

| Choice now | Alternative and trigger |
| --- | --- |
| Explicit Python state machine | Consider LangGraph when persistent resumable runs or review checkpoints across restarts become essential. MCP is a tool transport for additional clients. It does not enforce authorization or improve retrieval by itself |
| Single controller plus deterministic verifier | Compare an independent critic only on demonstrated residual errors, with equal token and latency budgets. Require a paired gain before adding agents |
| SQLite and FTS5, exact dense scan on eligible rows | Consider FAISS for measured local search cost and Qdrant for concurrent filtered serving. Keep time and authorization filtering before ranking |
| Frozen MiniLM and BGE-small candidates, optional MiniLM cross-encoder | Evaluate numeric, date and near-duplicate negatives. Only consider contrastive adaptation after a consistent domain failure, adequate reviewed training pairs and an isolated test set |
| Local CPU first | Batch offline indexing. Load a reranker only on demand. No cloud GPU or paid API required for the initial path. Require explicit permission and redaction for later external inference |

A 384-dimensional float32 matrix of 100,000 vectors occupies about 146.5 MiB before overhead. On the 16 GB MacBook Air target, measure peak resident memory, swap and cold/warm latency alongside the running predictor. Begin with one worker, batches of 16 and a proposed 4 GiB research-process budget. Reduce batch size or disable neural stages before increasing memory. These are sizing assumptions, not measurements.

Cache by authorization scope, cutoff, time mode, normalized request, approved source versions, index, model and policy fingerprints. Recheck access on every hit. Isolate caches between experimental arms. Trace only opaque run IDs, tool names, status codes, counts, versions, latency and token/cost totals. Never persist hidden reasoning.
