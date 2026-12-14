# 11 — Data Governance, Lineage and Versioning

## 1. Objectives

MOSAIC must preserve the relationship between original user inputs, extracted observations, normalized representations, retrieved evidence, computations and final outputs. This lineage is required for reproducibility, debugging and trustworthy reporting.

## 2. Artifact immutability

- Original uploads are immutable after ingestion.
- Each object is stored under a generated key and identified by SHA-256.
- Replacing an input creates a new artifact/version; it does not mutate the prior object.
- Derived artifacts record parent artifact IDs and transformation metadata.
- Reports link to the exact run and configuration that produced them.

## 3. Lineage graph

```mermaid
flowchart LR
  A[Original artifact] --> X[Extraction job]
  X --> E[Evidence items]
  E --> IR[Mathematical IR version]
  IR --> R[Retrieved evidence bundle]
  R --> T[Tool executions]
  T --> V[Verification checks]
  V --> O[Result and report artifacts]
  A -. source hash .-> O
  IR -. IR schema/version .-> O
  T -. tool/model versions .-> O
```

## 4. Required metadata

For each transformation, record:

- input artifact/evidence IDs and hashes;
- output artifact/evidence IDs and hashes;
- transformation name and version;
- code commit/container image digest where available;
- model/provider identifier and prompt/template version where applicable;
- configuration, seed and relevant solver tolerances;
- timestamp, run ID and trace ID.

## 5. Versioning policy

- API version: `/api/v1`; breaking changes require a new major API version.
- JSON Schema: semantic version in `schema_version`; additive optional fields may be minor, incompatible field/type changes require a major version.
- Workflow: explicit `workflow_version` stored on every run.
- Model: immutable model/provider revision per run where provider exposes it; if unavailable, record the returned model identifier and disclose that exact weights are not pinned.
- Dataset: version or content hash plus license/source metadata.

## 6. Reproducibility levels

- **Level 1 — traceable:** inputs, versions, configuration and tool trace are recorded.
- **Level 2 — rerunnable:** inputs and environment are available and deterministic components can be rerun.
- **Level 3 — numerically reproducible:** deterministic outputs match within stated tolerance and seed controls.
- **Level 4 — model reproducible:** training data, code, weights and runtime are available under compatible licenses.

Every report should state which level applies. External hosted model calls may prevent exact replay.

## 7. Governance checks

- Dataset licenses are recorded before benchmark inclusion.
- Personal or confidential source material is not added to shared benchmark corpora without authorization.
- Deletion cascades to derived embeddings and artifacts according to the retention policy.
- Schema migrations are reviewed and tested from both empty and previous-version databases.
