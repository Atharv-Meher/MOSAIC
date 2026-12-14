# 12 — Testing Strategy

## 1. Testing pyramid

```mermaid
flowchart TB
  E2E[End-to-end user journeys: small number]
  INT[Integration tests: API, DB, queue, worker, model adapters]
  COMP[Component tests: perception adapters, IR compiler, solvers, retrieval]
  UNIT[Unit tests: parsers, validators, math utilities, state transitions]
  UNIT --> COMP --> INT --> E2E
```

## 2. Test categories

- Unit: deterministic parsing, normalization, solver behavior and budget accounting.
- Contract: JSON Schema and OpenAPI compatibility.
- Integration: Postgres, object storage, queue and worker lifecycle.
- Model adapter: mocked provider contract plus live smoke tests outside normal CI.
- Evaluation: fixed datasets and metric thresholds.
- Security: authorization, file validation, prompt injection and resource limits.
- E2E: upload → run → verify → report.
- Regression: every confirmed failure becomes a fixture when licensing/privacy permits.

## 3. Required test fixtures

1. Exact algebraic system with known solution.
2. Geometry diagram with labelled points and explicit constraints.
3. Noisy geometric observation with known generating parameters.
4. CSV with known linear relationship and controlled noise.
5. PDF with known equation and source page.
6. Contradictory/insufficient problem statement.
7. Adversarial PDF containing instructions to bypass policy.
8. Malformed image and oversized document.
9. Worker timeout and queue redelivery.

## 4. Quality gates

- All unit tests pass.
- No contract breaking change without schema versioning.
- E2E AC-1 and AC-2 pass on deterministic fixtures.
- Solver checks reproduce expected values within documented tolerance.
- No unauthorized object access in security tests.
- Run events are ordered and traceable.
- No failed/inconclusive check is represented as passed.

## 5. CI pipeline

Lint/type-check → unit tests → schema validation → component tests → integration tests (service containers) → build containers → security/dependency scan → deploy preview → smoke test. Expensive model evaluations run on scheduled/manual workflows, not every commit.
