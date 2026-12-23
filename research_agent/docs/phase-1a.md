# Phase 1A local pilot

**Implementation complete for the narrow pilot; authentic binary validation pending.**

Everything runs in the separate research_agent directory. There is no dependency on the predictor, no model download, no retraining and no connection to the predictor database. The CLI runs offline on authorized local copies of two specified PDFs. It does not accept arbitrary URLs, SQL or code.

## Setup on a Mac

From the repository root:

```bash
cd research_agent
python3 -m venv .venv-research
source .venv-research/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Use Python 3.11 or later. Direct versions are pinned; a platform-specific transitive lock and production parser sandbox remain future work. The tests generate temporary synthetic PDFs and databases without internet or API prerequisites.

## Import authorized files

Review [source checks and permissions](pilot-source-review.md). Obtain the two specific files through authorized access. Keep them outside the repository. The processing authorization string records the actual permitted use; it is supplied by the operator and is not inferred from a public link.

```bash
python -m nse_research ingest TCS ~/Downloads/TCS.pdf --authorization "REPLACE with actual basis for permitted local processing"
python -m nse_research ingest INFY ~/Downloads/INFY.pdf --authorization "REPLACE with actual basis for permitted local processing"
```

Data defaults to ~/.local/share/nse-research-agent. A custom --data-dir must be outside the checkout, owned by the user and inaccessible to group/other accounts. No data files go into Git. The program records SHA-256, source URL, registered UTC time, source-use record, parser version, raw cell values, coordinates, headers and canonical candidates. It does not create another copy of the PDF by default. Keep the independently authorized originals. Add --retain-pdf only if retention permission covers another private copy.

Receipt is assigned when the document registers, never from a filing date or supplied past timestamp. Identical bytes are deduplicated and different versions appended. A candidate cannot answer until reviewed. Unknown/ambiguous layout, wrong scope, unit, date, failed attribution reconciliation or damaged PDFs are rejected.

## Review and compare

Open the exact local PDF. Compare its page, headers, value, accounting basis and source identity to the candidate report. Copy [TCS](review_templates/TCS.json) and [INFY](review_templates/INFY.json) review templates to a private folder. Fill the document_id and sha256 from ingest and set the reviewer ID. Verify every field against the exact PDF independently of parser output. A source URL is operator-attested provenance; the local reader cannot authenticate its origin.

```bash
python -m nse_research review ~/Downloads/TCS.pdf ~/Downloads/TCS-review.json
python -m nse_research review ~/Downloads/INFY.pdf ~/Downloads/INFY-review.json
python -m nse_research compare --format markdown
python -m nse_research compare
python -m nse_research compare --mode public
```

Review checks exact file hashes, all required cell fields and stored source URL. The compare command validates the bundle against Phase 0 v0.1 JSON Schema and emits claims and citations or renders a table with page links. It handles partial data, conflicting reviewed versions and absent review. Observed mode requires registration and review by cutoff. Use --as-of with an ISO-8601 timezone-aware time. Missing/ineligible observations are reported uniformly to avoid exposing future records. Public mode abstains until version-specific release evidence is implemented. The evidence digest covers the selected answer payload, not a future full retrieval corpus manifest.

```bash
python -m nse_research revoke DOCUMENT_ID
```

Revocation excludes the document irrespective of historical cutoff. The append-only catalogue does not erase retained raw bytes on revocation. If rights require actual deletion, remove unauthorized local copies and rebuild from eligible documents. Keep a prior catalogue only if permitted.

## Constraints and gates

- Parsing has size/page/word limits and a timed subprocess with reduced environment. It is not an OS sandbox. Do not accept external untrusted files in an API before adding process-level resource isolation.
- Only these two June 2025 layouts are supported. Scans and changed layouts can fail closed. No OCR, automatic correction precedence, broader document ingestion or other metrics yet.
- A local hash identifies bytes without independently proving who published them or that an operator performed a review. Verify source and permissions before use.
- To fully validate Phase 1A, run ingestion on both authentic PDFs, check all four values and anchors, confirm idempotency with the same bytes, review exact hashes and confirm four source-backed observed-history claims. A mismatch blocks the document.
