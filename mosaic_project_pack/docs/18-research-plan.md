# 18 — Research Plan

## 1. Proposed research question

Can a typed multimodal intermediate representation combined with adaptive tool selection and independent verification improve verified problem-solving quality per unit of compute over fixed VLM/RAG/tool pipelines?

This is a hypothesis, not a novelty claim. A literature review and controlled experiments are required before claiming contribution.

## 2. Candidate contributions

1. **Typed multimodal IR:** unify extracted symbols, entities, relationships, units, equations and source provenance.
2. **Applicability-aware retrieval:** rank evidence using semantic relevance plus mathematical structure and assumptions.
3. **Adaptive tool policy:** select retrieval, perception, symbolic or numerical tools according to estimated quality gain and cost.
4. **Verifier-guided recovery:** use structured check failures to request targeted re-perception/retrieval/recomputation.

## 3. Hypotheses

- H1: Typed IR reduces downstream solver errors caused by ambiguous natural-language descriptions.
- H2: Applicability-aware formula retrieval improves relevant-evidence precision over dense-only retrieval.
- H3: Adaptive routing reduces average execution cost at a matched verified success rate.
- H4: Independent verification reduces false acceptance compared with LLM self-assessment.

## 4. Baselines

- Direct VLM answer.
- VLM with a fixed calculator/Python tool.
- Dense retrieval + generation.
- Sparse+dense retrieval + reranking.
- Fixed workflow with deterministic solvers.
- Heuristic adaptive workflow.

A learned policy is added only after sufficient logged training data exists.

## 5. Ablations

Remove IR normalization; remove provenance; remove formula-aware retrieval; disable verifier; disable adaptive routing; reduce execution budget. Evaluate which components create measurable benefit.

## 6. Experimental protocol

- Pre-register metrics and acceptance thresholds before test execution.
- Use fixed train/validation/test partitions.
- Ensure test problems are not near-duplicates of training data.
- Record model/provider version, temperature, seed, prompt/template version and tool versions.
- Run repeated trials for nondeterministic components.
- Use paired comparisons on identical cases.
- Report confidence intervals, failures and compute cost.

## 7. Research ethics and limitations

Use appropriately licensed datasets and record attribution. Do not upload private/user data to external model providers without disclosure and consent. Avoid claiming formal proof, scientific discovery or state-of-the-art performance unless the exact method and evaluation support it.

## 8. Publication readiness checklist

- Clear research gap established by literature review.
- Reproducible implementation and environment.
- Strong baselines and ablations.
- Adequate test size and confidence intervals.
- Failure analysis and limitations.
- Dataset/model licenses.
- Artifact availability and instructions.
- Claims strictly match measured evidence.
