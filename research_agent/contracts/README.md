# Pilot wire contracts

[research.schema.json](research.schema.json) is a Draft 2020-12 JSON Schema. Validate with date, date-time and URI format checking enabled. Require the expected root type at each boundary. The top-level union exists for contract testing. Version 0.1 covers numerical research and two optional export records only.

| Definition | Role |
| --- | --- |
| request | Resolved scope after intent validation. Quarter ends are explicit, unique and increasing. One or two issuers, up to eight quarters, up to three metrics |
| document, cell, fact | Version and clock → precise table anchor → reviewed typed value. IDs resolve inside the pinned evidence manifest |
| calculation, claim, gap, answer | Ordered operands → derived value → linked citations or explicit missing slots. Disputes are gaps with both cell IDs. A completely disputed request abstains from giving a single value |
| bundle | Portable restricted audit payload for a numeric answer. Filter the response for the user's access. No arbitrary prose or private reasoning field |
| forecast, news, export | Sanitized adapter file. Independent from research bundles. Never accept arbitrary exports supplied by the model |

## Contract fixtures

All examples use invented inputs, reserved test domains, placeholder hashes and synthetic identifiers. They are never eligible for ingestion, training, evaluation or a user-facing answer.

- [Public history](examples/public.json) includes a release exactly at the cutoff. The illustrative change from 100 to 105 produces 5%.
- [Observed history](examples/observed.json) uses the same cutoff. The second release arrived five minutes later, so the comparison is incomplete.
- [Abstention](examples/abstention.json) asks only for the missing quarter using an equivalent UTC cutoff.
- [Export](examples/export.json) shows the only allowed saved forecast fields and a policy headline without a publication time.

For a structural check run the following from research_agent with Python and jsonschema 4.26.0 plus format dependencies available.

```python
import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

root = Path("contracts")
schema = json.loads((root / "research.schema.json").read_text())
Draft202012Validator.check_schema(schema)
check = Draft202012Validator(schema, format_checker=FormatChecker())
for path in sorted((root / "examples").glob("*.json")):
    check.validate(json.loads(path.read_text()))
    print(path)
```

## Semantic checks required before serving

Schema validation checks shape. The implementation must separately enforce the following rules.

1. Reject duplicate JSON keys, oversized inputs, untrusted manifests, test records, unauthorized URLs, invalid hashes and revoked rights. Verify the exact source bytes, publication proof, review and definition records against the local registry.
2. Require unique IDs, no dangling links, no extra evidence outside scope and no circular references. Verify that version, symbol, dates, fiscal period, scope, definition and source match. Validate every clock before retrieving. Unknown public time requires null proof and bound. A known public bound requires both.
3. Require strict quarter lengths per issuer calendar, monotonic dates and the [accounting rules](../docs/evidence.md). Recompute original-unit conversions and every result from eligible operands. An operation must match the question. Inputs must be reviewed facts. A claim's citation IDs must exactly cover the underlying cells.
4. Each requested slot must resolve to exactly one accepted fact or a justified gap. An answer cannot conceal a required comparison gap. Reject unsupported claims even if IDs exist. Reconcile conflicts independently of rank. Suppress missing or disallowed evidence from the payload.
5. Enforce [adapter invariants](../docs/boundary.md) for time, feeds, version, session dates, step order, source permissions and file digest. Treat unknown versions as incompatible. The transport manifest carries the export digest separately.

Reject malformed requests before creating a bundle. Return only a stable failure code and run ID for access denial, invalid input or internal errors. Missing eligible evidence is an audited abstention. Future narrative claims, non-PDF locators, other reporting bases, forecast explanations and additional issuers require new reviewed contracts and regression cases.

## Reproducing rejection checks

Each [negative case](negative-cases.json) contains a fixture name, JSON pointer, replacement or added value and description. Apply each mutation to a fresh copy. Run this in the same Python session as the structural check.

```python
for name, pointer, value, description in json.loads((root / "negative-cases.json").read_text()):
    record = json.loads((root / "examples" / (name + ".json")).read_text())
    target = record
    *path, key = pointer[1:].split("/")
    for part in path:
        target = target[int(part)] if isinstance(target, list) else target[part]
    if isinstance(target, list):
        target[int(key)] = value
    else:
        target[key] = value
    if check.is_valid(record):
        raise ValueError(description)
    print("Rejected", description)
```
