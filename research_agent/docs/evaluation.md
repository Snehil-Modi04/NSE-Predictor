# Evaluation protocol v0.1

**Design targets only.** No annotated benchmark, final questions, trained model or measured performance exists in this directory. Validate this plan on development data. Freeze a versioned, signed-off protocol and immutable manifests before opening the test partition.

## 1. Ground truth and leakage control

Target 200 independently checked questions. Primary categories are disjoint. Secondary tags may overlap.

| Primary category | Development | Sealed test |
| --- | ---: | ---: |
| Direct fact | 19 | 6 |
| Financial table | 22 | 8 |
| Arithmetic | 22 | 8 |
| Cross-company | 19 | 6 |
| Temporal | 15 | 5 |
| Multi-document | 15 | 5 |
| Conflict | 15 | 5 |
| Unanswerable | 11 | 4 |
| Adversarial | 12 | 3 |
| **Total** | **150** | **50** |

Start with development only. The TCS/INFY pilot is for debugging. Expand issuers, sectors, time blocks and reporting layouts before attempting a broader claim. Preserve genuine examples of revised filings, wrong scope, incorrect period, near-matching rows, missing releases, injection and misleading premises. Include the same question before and after publication within one partition.

- For each item record an opaque ID, block ID, category, question, scope, cutoff and clock, corpus manifest, required answer slots, allowed alternatives, graded evidence sets, exact page/cell locators, operation, unrounded inputs, units, accepted precision, expected gaps, abstention rationale and rubric.
- One human extracts evidence from the original source. A second independently checks the source and recomputes the answer without viewing system output. Resolve discrepancies before inclusion. Exclude disputed labels or convert them into explicit conflict items. Record reviewer IDs, adjudication and agreement. Never generate gold from the parser being evaluated.
- Assign related filings, revisions, mirrored documents, shared decisive cells, paraphrases and calculation variants to a common block before splitting. Keep connected blocks intact. Reserve later and unseen issuer blocks where feasible. If shared documents connect too many items, expand the corpus or report reduced counts. Never split a block to meet a quota.
- Separate benchmark prompts, gold, traces and reviewer notes from retrieval. A test filing may enter the eligible search corpus at evaluation time. Its questions, labels and derived negatives may never enter tuning, few-shot examples or the training index. Physically restrict sealed material. Freeze corpus, time rules, test IDs, prompts, model revisions, dependency lock, random seeds, scoring code and release rule before a single final run. An examined holdout becomes development material.
- Keep retrieval references at stable source spans independent of chunking. Grade 2 for decisive, 1 for useful context and 0 for unrelated. Mark acceptable alternative evidence for a slot. Count duplicate spans once. Report incomplete relevance judgments.

## 2. Controlled comparisons

Use the same generator revision, decoding settings, questions and maximum total generation budget. Fix scope, safety rules, clock and accessible evidence for all retrieval arms. Keep outputs isolated from one another. Repeated questions get separate caches. No unrestricted browsing or tools for baselines.

| Arm | Enabled mechanisms |
| --- | --- |
| A | LLM only, no supplied corpus or tools. Grade factual correctness separately from unverified sourcing |
| B | Conventional dense retrieval and one generation pass |
| C | Same dense model plus BM25, reciprocal rank fusion and cross-encoder reranking |
| D | C plus bounded decomposition, structured facts, deterministic calculations and verification |

The deterministic pilot is a distinct sanity baseline. Measure development variants for sparse only, dense only, hybrid without reranking, plain versus table-aware chunks, optional period/issuer hints, single-hop versus multi-hop, with and without calculation tools and with and without verification in isolated evaluation. Time and authorization filters always remain mandatory. Never show unverified variants to users. Change one factor per contrast and record negative results. Treat D vs C as the primary planned comparison and other contrasts as exploratory.

## 3. Retrieval mathematics

- Use normalized embeddings. Dense score is q·d / (||q|| ||d||). Reject zero or invalid vectors. Start with [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) as candidates. Pin revisions, preprocessing and truncation policy before testing.
- For BM25, each query term contributes IDF × f(k1+1) / (f + k1(1−b+bL/avgL)), where f is its occurrence count in the chunk and L its token length. Record tokenizer, corpus, implementation and parameters. [SQLite FTS5](https://www.sqlite.org/fts5.html#the_bm25_function) ranks better matches with lower bm25 values. Convert to ascending ordinal ranks.
- Reciprocal rank fusion sums 1/(60 + rank) across lists containing the item, ranks starting at one. Use stable evidence IDs to break ties. Initial development setting is 20 per retriever, rerank the best 20 fused candidates, return up to 10.
- Test [cross-encoder/ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) on joint query and passage input. Rank by its logit. Never present it as a calibrated probability. Preserve table header, parent row and period within the token limit. If relevant content was truncated, fetch the original before citing.
- Mine wrong-quarter, wrong-company, wrong-definition and standalone distractors from development only. Consider a separate training split and a contrastive loss only if persistent measured failures justify it. Never optimize against the sealed test.

## 4. Scoring and release decision

Primary endpoint is the fraction of all questions answered completely correctly with every material claim supported, including appropriate abstention or disclosure of an unresolved conflict. A missing required slot, incorrect unit, invalid time, unsupported assertion or false abstention fails the item. Score underlying answer correctness separately. Blind human reviewers to configuration for non-deterministic language judgments. An LLM judge cannot certify correctness.

| Metric | Scoring rule |
| --- | --- |
| Recall@k / MRR / nDCG@k | Fraction of required evidence groups covered, reciprocal first decisive rank or zero, and sum of (2^grade−1)/log2(rank+1) divided by ideal gain. Evaluate k=5,10 on answerable retrieval items. Report N/A when no reference or retrieval |
| Citation precision and recall | Supported claim–citation links / all supplied links, and required material claims with complete support / all required material claims |
| Numerical accuracy | Correct numeric slots / required numeric slots, including missing values as failures. Also report accuracy conditional on attempted slots. Require correct entity, period, basis, unit and sign. Compare exact decimals after registered rounding |
| Unsupported claim rate | Unsupported material assertions / all material assertions. Report answer coverage, conflict handling and number of assertions alongside |
| Abstention | Precision and recall of required abstentions plus false refusal rate on answerable cases. Score partial answers against required slots |
| Tool success | Valid completed calls / attempted calls including retries. Also count tasks completed within budget, timeout and refusal reasons |
| Resource use | Cold and warm p50/p95 end-to-end wall time, sample count, peak RSS, index size, calls, input/output tokens, API charges and hardware. Report indexing separately |

Report raw numerators and denominators. Undefined rates are N/A. Report per-category counts and paired question-level differences. Resample whole evidence blocks with replacement 10,000 times with seed 20261224, retaining paired outputs and recomputing the difference each time. Give 95% percentile intervals and the number of independent blocks. With too few blocks for credible inference, show descriptive results and collect more. Use Holm adjustment for any additional confirmatory contrasts. Do not use post-hoc subgroup wins for promotion.

Proposed gates for a later release are Recall@10 ≥90%, citation precision ≥95%, required numerical accuracy ≥98%, unsupported rate ≤3%, abstention recall ≥90%, tool success ≥99% and simple warm-query p95 ≤10 seconds on the target Mac. Require zero observed time leaks, unauthorized actions, or predictor changes. Any such failure blocks release. Safety limits are never traded for speed. A small passing sample does not demonstrate population reliability.

Promote D over C only if the paired primary improvement has a positive lower 95% bound, all applicable gates pass, and there is no unresolved material regression in numeric correctness or abstention. Otherwise keep the simpler qualified path, or keep the system in development if none qualifies. No configuration changes the predictor.
