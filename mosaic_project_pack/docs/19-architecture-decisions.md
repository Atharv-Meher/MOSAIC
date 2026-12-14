# 19 — Architecture Decision Records (ADRs)

Use one ADR per material architecture choice. Status: `proposed`, `accepted`, `superseded` or `rejected`.

## ADR-001 — Modular monolith plus isolated workers

- Status: accepted
- Context: one-developer MVP; need clear boundaries without distributed-systems overhead.
- Decision: one API codebase with modules and a separate worker process/container.
- Consequences: simpler deployment; worker/API may scale independently later; module boundaries must be enforced in code.

## ADR-002 — Next.js App Router for the UI

- Status: proposed
- Context: interactive product interface with server-rendered pages and client-side workbench components.
- Decision: Next.js App Router with TypeScript, Tailwind and component library.
- Consequences: shared TypeScript contracts where practical; keep long-running AI execution in Python backend.

## ADR-003 — FastAPI and Pydantic contracts

- Status: proposed
- Context: Python-first ML/scientific ecosystem and typed HTTP APIs.
- Decision: FastAPI, Pydantic models and OpenAPI generation.
- Consequences: backend validation is the source of truth; maintain explicit API compatibility.

## ADR-004 — PostgreSQL as system of record

- Status: proposed
- Context: relational workflow data plus vector retrieval needs.
- Decision: PostgreSQL, with pgvector where retrieval requires embeddings.
- Consequences: one primary data store for MVP; do not add a separate vector DB until measured need.

## ADR-005 — Deterministic tools before autonomous code generation

- Status: accepted
- Context: mathematical correctness and public execution security.
- Decision: implement allow-listed typed solvers; do not execute model-generated arbitrary code on API host.
- Consequences: smaller tool surface; more predictable verification and sandboxing.

## ADR-006 — Fixed baseline before adaptive policy

- Status: accepted
- Context: adaptive routing cannot be evaluated without a baseline and outcome data.
- Decision: implement fixed workflow, then heuristic policy, then learned policy after collecting trajectories.
- Consequences: honest experimental claims and measurable improvement.

## ADR-007 — Verification is a first-class result field

- Status: accepted
- Context: model-generated explanation is not proof of correctness.
- Decision: all results carry explicit checks and statuses.
- Consequences: UI and APIs distinguish passed, failed, inconclusive and not applicable.

## ADR-008 — CPU-first MVP

- Status: accepted
- Context: deployment cost and developer hardware constraints.
- Decision: core demo must run without a dedicated GPU; GPU path is optional.
- Consequences: use compact models/API adapters and bounded workloads; benchmark CPU performance.
