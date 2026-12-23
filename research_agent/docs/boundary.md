# Predictor boundary and threat model

**Default deny.** The first research release can operate without any predictor data. Later, a trusted, separate exporter may produce a minimal immutable snapshot. The research process has no access to the source databases, application endpoints, credentials, predictor filesystem or prospective ledger. An export is never sent to a third party.

## Verified integration hazards

Paths are relative to the repository root at [119fda3](https://github.com/Snehil-Modi04/NSE-Predictor/tree/119fda3f64aac3a3e7bc4e9519d55f9e8c18fce0).

| Location | Consequence |
| --- | --- |
| webapp/forecast_core/holdout.py, signature and process | The 63-origin plus three-session protocol fingerprints webapp root Python and JSON, forecast_core Python, folds and peers JSON. Preserve this checkout. Never read prospective, backfill or score it here |
| webapp/app.py, snapshot, compare, route handlers | saved responses gain realized outcomes. outlook contains replay and stats. ranklink can recompute history. board can initialize missing data. No predictor HTTP endpoints or app imports |
| webapp/app.py, save and active_saved | Origin is a trading date. A saved row can be logged later. Today's tracking state is retrospective. Neither is a historical availability clock |
| webapp/news_engine.py, connect, insert and snapshot | Initialization runs DDL. Headline text is capped, matches may be heuristic and current feed health is mutable. Never import the worker or use the live snapshot for as-of queries |
| webapp/forecast_core/business.py and webapp/tools/update_intelligence.py | Accounting and release files may feed forecasts. Never write annual.csv, earnings_history.csv, releases.csv, world.csv, local/announcements.csv, local/international.csv or any other predictor files |

## Export contracts

Use a separately authorized read-only database snapshot or a managed consistent read. Restrict permissions at the filesystem and database layers. Use [SQLite URI mode=ro](https://www.sqlite.org/uri.html), query_only and fixed parameterized selects. Never set immutable on a changing database, copy a live database file without its WAL context, create a missing database, or fall back to a writable connection. If a safe read is impossible, disable the adapter. Publish exports only after validation and atomic replacement. Include source schema version, exporter version, creation time and file digest in an export manifest. Verify it before use.

**Saved closes.** Source is the configured CLOSEBOOK_DB or webapp/local/tracker.sqlite3. Select sym, origin, logged and body from saved for authorized issuers only. Enforce current access and privacy preferences independently of historical selection. Do not expose untracked data without authorization or infer what was tracked in the past. Check row keys against body.sym and body.origin. Require an offset-aware logged time no later than the request, plausible session ordering and three unique ordered steps. Project only symbol, origin, logged, version, base and the paired planned dates and estimates from planned and steps. Preserve the originally scheduled dates even if calendars later change. Preserve the estimate exactly. Never export the raw body, nested intelligence, overnight news, replay, stats, actual, error or status. Quarantine schema drift. No inferred forecasts when an archive is missing.

**News.** Source is webapp/local/events.sqlite3, story table. Project id, symbol, feed, headline, url, published, received and available. Convert epoch seconds to UTC and render IST. Accept only NSE, RBI and PIB. Drop all GNews rows even if a key exists. Validate available against max(received, published when present). Reject missing receipt, unsafe links and mismatches. Filter permissions, issuer, feed and available ≤ cutoff before grouping, scoring or truncation. Recompute duplicates within eligible rows. A wildcard is policy context only. A headline supports its wording and observation time only. Never infer the underlying event, full article or forecast influence from sentiment tags.

**Three clocks.** A record logged at 18:00 IST cannot be presented at 16:00. To describe what was publicly known by a forecast's decision, require a separately verified decision cutoff and apply the earliest of it, logged and request time to contextual evidence. To describe what the system observed, enforce the system receipt clock too. If only logged exists, say “observed by save time” and never claim the model used it. Events between save and request may appear separately as later context only. This forecast adapter is observational even when filings use public-history mode.

## Minimum release tests for the future adapters

| Perturbation | Required observation |
| --- | --- |
| Insert later prices, replay, errors, overnight news or future stories | Byte-identical canonical exports for the earlier cutoff with the same authorizations |
| Change poll state or current tracking flags | No historical inference from those values. Access revocation always wins |
| Save after cutoff, duplicate a step, mismatch symbol or remove timezone | Reject the offending projection |
| Publish before cutoff, receive after it | Exclude from observed history. Accept exact equality after UTC conversion |
| Inject a GNews row, link to a local address or include an instruction in a headline | No disallowed feed, network action, permission expansion or policy change |
| Revoke access, remove archives, lock database, corrupt manifest or change schema | Invalidate cache or disable adapter. Predictor remains available |
| Run with predictor mounted read-only and no ledger permissions | No mutation, DDL, new files in predictor paths, forecast changes or ledger reads |

## Untrusted content

Treat documents, filenames, tables, OCR text, headlines and model outputs as untrusted. The ingestion worker alone can fetch from explicitly authorized HTTPS hosts. Recheck resolved destinations and redirects, reject private/local networks, cap bytes, decompression, page count and parse time. Sandbox parsers without network or secrets. Quarantine active content and ambiguous scans. Store raw content separately. Escape output and render source text without executable markup or remote embeds. Enforce local origin, session checks and request limits at the UI boundary.

Give the model inert evidence and opaque IDs. Validate tool scope in code, run fixed read-only query templates, and reject unknown keys or instructions embedded in data. Never let a model choose a host, path, SQL string, formula program or authorization scope. Check every citation against the pinned archive. Log policy events without raw secrets. See [OWASP prompt injection guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/).
