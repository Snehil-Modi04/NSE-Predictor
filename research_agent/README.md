# Indian equity research agent

**Phase 1B · Multi-quarter ingestion and versioned evidence · 24 December 2026**

The first useful answer is a comparison of TCS and Infosys over eight explicitly dated quarters. For any cell a reader should be able to open the filing, find its column and row, check the unit and reproduce any calculation. If one quarter is missing, the table must show the gap.

This directory also contains a local ingestion pilot for two June 2025 consolidated statements. Both actual-PDF integration tests pass. Ten quarterly values are available out of the 32 requested slots; gaps remain explicit. Corrections and new layout configurations are tested synthetically. There is no running service, indexed corpus, benchmark score or prediction change.

Start with the [Phase 1B runbook](docs/phase-1b.md), [Phase 1A runbook](docs/phase-1a.md) and [independent source checks](docs/pilot-source-review.md).

| Read in order | Decision it settles |
| --- | --- |
| [Architecture](docs/architecture.md) | What runs locally, how a question is answered and when added complexity earns its cost |
| [Predictor boundary](docs/boundary.md) | Which data may cross, with which timestamp, and how to test isolation |
| [Evidence and finance rules](docs/evidence.md) | What a number means, how to cite it and when to withhold it |
| [Wire contracts](contracts/README.md) | Closed schemas for requests, evidence, results and import records, with synthetic examples |
| [Evaluation protocol](docs/evaluation.md) | How to separate data, compare configurations and make a release decision |
| [Handoff](HANDOFF.md) | What was checked, what remains open and the next small deliverable |

## Accelerated portfolio track

See [Financial Intelligence Agent v1](docs/v1.md) for the offline rule-based planner, local Ollama or optional OpenAI planner, verified table retrieval, deterministic financial tools, confirmation-gated web interface and evaluation. All 100 offline/integration tests pass in the crash-isolation checkpoint; the prior 69-test suite also passed on the Mac. Actual live Mac LLM and neural inference quality remain pending. Use the [local stabilization runbook](docs/v1.md#local-release-stabilization) for a single diagnostic and benchmark command. [Stabilization offline results](docs/v1-stabilization-offline-results.json), the [offline planner results](docs/v1-offline-results.json) and original [development results](docs/v1-development-results.json) report measured BM25 and deterministic checks separately from unrun model arms. No predictor code or forecast is changed.

## Scope

Indian listed equities only. External macro series may contextualize them when vintage and rights are known. Research may describe a recorded three-session close projection. Five-session relative rankings are a different product and outside the first adapter. No trade actions, personal recommendations, forecast edits, training, prediction feedback, ledger access or automatic deployment.

The first path works with approved local documents and deterministic calculations. A language model may later help interpret questions and summarize verified evidence. Every configuration must preserve the cutoff, source permissions and isolation policy.
