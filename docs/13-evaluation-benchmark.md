# 13 — Evaluation and Benchmark Specification (MOSAIC-Bench)

## 1. Purpose

Evaluate the end-to-end system and each module independently. Report measured results, not product claims. All comparisons must use the same test cases, budget and model versions.

## 2. Benchmark tracks

### Track A — Multimodal extraction

Inputs: diagrams, equation images, tables, charts and technical document pages.  
Metrics: character error rate for OCR; equation exact match/normalized match; entity precision/recall/F1; relation F1; source-region IoU or localization score.

### Track B — Mathematical solving

Inputs: supported algebra, geometry, calculus and linear algebra cases.  
Metrics: exact answer accuracy where possible; normalized residual; constraint satisfaction; solver completion; verification pass rate; false acceptance rate.

### Track C — Retrieval

Inputs: questions with relevant source spans/formulas/theorems labelled.  
Metrics: Recall@K, MRR, nDCG@K, source-region accuracy, formula structural match, applicability precision, evidence coverage and latency.

### Track D — Data analysis

Inputs: synthetic datasets with known generating process and selected public datasets with usage terms.  
Metrics: schema extraction accuracy, data validation detection, predictive metrics, parameter recovery, interval coverage and report reproducibility.

### Track E — Agent runtime

Inputs: tasks with expected tool paths and acceptable alternatives.  
Metrics: task completion, tool-selection accuracy, unnecessary tool calls, retry count, recovery success, budget adherence and trace completeness.

### Track F — Systems

Metrics: P50/P95 latency, throughput, queue wait time, worker utilization, memory, API error rate, cost per successful verified task.

## 3. Core comparisons

1. Direct VLM vs VLM + tools vs MOSAIC structured IR + verifier.
2. Dense-only retrieval vs sparse+dense vs typed formula-aware retrieval.
3. Fixed pipeline vs heuristic adaptive controller; learned policy only after sufficient data exists.
4. Single solver vs solver plus independent verification.
5. Same workflow with and without explicit provenance constraints.

## 4. Dataset protocol

- Keep train/validation/test splits disjoint by underlying problem source, not merely random image crops.
- Record license and source URL for every external dataset.
- Use synthetic generated geometry/algebra cases for exact ground truth.
- Keep a hidden or sealed test set for final comparisons.
- Stratify by problem domain, image quality, diagram complexity, ambiguity and noise.
- Report sample size and confidence intervals.

## 5. Statistical reporting

For proportions, report confidence intervals. For metric differences, use paired comparisons on identical cases. Run multiple seeds where stochastic inference is involved. Report mean, standard deviation and tail behavior. Do not overstate small improvements without uncertainty estimates.

## 6. Failure taxonomy

- Perception: missed symbol, wrong label, wrong relation.
- Representation: invalid/ambiguous IR, unit mismatch.
- Retrieval: irrelevant or inapplicable evidence.
- Planning: wrong tool or unnecessary action.
- Computation: solver failure or numerical instability.
- Verification: false pass, false fail or inconclusive check.
- Orchestration: state corruption, retry loop or budget breach.
- Reporting: unsupported claim, missing citation or provenance mismatch.

## 7. Release report

Every tagged release should include a benchmark summary, commit, environment, model versions, dataset hashes, metrics, confidence intervals, failed cases, known limitations and commands to reproduce the run.
