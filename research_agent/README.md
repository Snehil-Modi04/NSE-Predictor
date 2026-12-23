# Indian equity research agent

**Phase 1C · Cross-sector source coverage checkpoint · 24 December 2026**

The first useful answer is a comparison of TCS and Infosys over eight explicitly dated quarters. For any cell a reader should be able to open the filing, find its column and row, check the unit and reproduce any calculation. If one quarter is missing, the table must show the gap.

This directory also contains a local ingestion pilot for two June 2025 consolidated statements. Both actual-PDF integration tests pass. Ten quarterly values are available out of the 32 requested slots; gaps remain explicit. Corrections and new layout configurations are tested synthetically. There is no running service, indexed corpus, benchmark score or prediction change.

The optional Phase 1C coverage harness prepares a 50-company pilot offline, retains secondary data separately, and resumes an authorized collection run. No live 50-company collection or provider accuracy benchmark has been performed. See [Phase 1C](docs/phase-1c.md) and [secondary pilot runbook](docs/secondary-pilot.md).

Start with the [Phase 1B runbook](docs/phase-1b.md), [Phase 1A runbook](docs/phase-1a.md) and [independent source checks](docs/pilot-source-review.md).

| Read in order | Decision it settles |
| --- | --- |
| [Architecture](docs/architecture.md) | What runs locally, how a question is answered and when added complexity earns its cost |
| [Predictor boundary](docs/boundary.md) | Which data may cross, with which timestamp, and how to test isolation |
| [Evidence and finance rules](docs/evidence.md) | What a number means, how to cite it and when to withhold it |
| [Wire contracts](contracts/README.md) | Closed schemas for requests, evidence, results and import records, with synthetic examples |
| [Evaluation protocol](docs/evaluation.md) | How to separate data, compare configurations and make a release decision |
| [Handoff](HANDOFF.md) | What was checked, what remains open and the next small deliverable |

## Scope

Indian listed equities only. External macro series may contextualize them when vintage and rights are known. Research may describe a recorded three-session close projection. Five-session relative rankings are a different product and outside the first adapter. No trade actions, personal recommendations, forecast edits, training, prediction feedback, ledger access or automatic deployment.

The first path works with approved local documents and deterministic calculations. A language model may later help interpret questions and summarize verified evidence. Every configuration must preserve the cutoff, source permissions and isolation policy.
