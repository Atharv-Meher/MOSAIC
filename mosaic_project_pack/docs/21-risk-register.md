# 21 — Risk Register

| ID | Risk | Likelihood | Impact | Mitigation / trigger |
|---|---|---:|---:|---|
| R-01 | VLM misreads mathematical relations | High | High | Editable IR, confidence flags, independent constraints; show ambiguity |
| R-02 | Scope exceeds 40 hours | High | High | Enforce MVP cut line and acceptance criteria |
| R-03 | Retrieval returns mathematically inapplicable evidence | Medium | High | Applicability checks and provenance; measure precision |
| R-04 | Solver returns numerically unstable result | Medium | High | Conditioning/residual checks, bounded solvers, report inconclusive |
| R-05 | LLM/tool execution cost grows | Medium | Medium | Central budgets, cache deterministic artifacts, per-user quotas |
| R-06 | Public worker abused for code execution | Medium | Critical | No arbitrary execution; isolated allow-listed tools |
| R-07 | External provider outage | Medium | Medium | Capability-aware fallback or graceful unsupported result |
| R-08 | Benchmark leakage/near duplicates | Medium | High | Group split by source and sealed test set |
| R-09 | Dataset/license uncertainty | Medium | High | Use synthetic or verified licensed assets and record attribution |
| R-10 | Deployment platform kills long jobs | Medium | High | Persistent worker host and queue-backed execution |
| R-11 | Documentation claims exceed implementation | Medium | High | Feature status labels: implemented/planned/deferred |
| R-12 | Weak research novelty | Medium | High | Literature review, baselines, ablations and cautious claims |

## Risk review cadence

Review at sprint start, before public deployment and before every research-results release. High/critical risks must have a named mitigation and test evidence before launch.
