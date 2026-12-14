# 25 — Requirements Traceability Matrix

This matrix connects user requirements to architecture modules, API/contracts, tests and observable evidence. Update it whenever a requirement changes.

| Requirement | Module / design | Contract or endpoint | Test / benchmark evidence | Release |
|---|---|---|---|---|
| FR-001 Workspace and run creation | API, persistence | `/workspaces`, `/problems`, `/runs` | API integration + authorization tests | MVP |
| FR-002 Image/PDF/CSV upload | Ingestion, object storage | `/artifacts` | Type/size/signature and upload tests | MVP |
| FR-003 Evidence extraction and provenance | Perception, evidence store | EvidenceItem schema | Extraction fixtures, source-location checks | MVP |
| FR-004 Typed mathematical representation | IR compiler | Mathematical IR schema | Schema and semantic validation tests | MVP |
| FR-005 Symbolic computation | Math engine | Solver tool contracts | Exact algebra and substitution fixtures | MVP |
| FR-006 Numerical computation | Numerical engine | Solver tool contracts | Known-parameter recovery and residual tests | MVP |
| FR-007 Evidence retrieval | RetrievalOS | EvidenceItem schema | Recall@K, MRR, applicability precision | MVP baseline / Release 1 depth |
| FR-008 Stateful orchestration | Agent runtime | Run and RunEvent | State transition and retry tests | MVP |
| FR-009 Independent verification | Verifier | Verification result object | False acceptance and residual tests | MVP |
| FR-010 Traceability | Event store and observability | RunEvent schema, `/events` | Trace completeness integration test | MVP |
| FR-011 Reproducible report | Reporting | `/result` | Re-run hash/config/seed comparison | MVP |
| FR-012 Deployment and health | Deployment | `/health/live`, `/health/ready` | Smoke test and readiness checks | MVP |
| FR-013 Structured formula/theorem retrieval | RetrievalOS | Retrieval module contract | Formula structural match / theorem applicability | Release 1 |
| FR-014 Learned routing | Model engineering | Router interface | Matched-budget policy evaluation | Release 2 |
| FR-015 Model experiment UI | Model Lab | MLflow adapter | Model artifact and metrics traceability | Release 1 |
| FR-016 Video/audio ingestion | Ingestion/perception | Evidence location extensions | Timestamped event extraction benchmark | Release 3 |
| FR-017 Formal verification | Formal math adapter | Proof-obligation contract | Kernel-checked proof rate | Release 3 |
| FR-018 Neural scientific models | Scientific ML plugins | Model/experiment contracts | Held-out scientific prediction benchmarks | Release 3 |

## Traceability rule

A requirement is not complete because its code exists. It is complete only when the acceptance criterion is testable and its evidence is recorded. Deferred requirements must remain labelled as deferred in the product UI and README.
