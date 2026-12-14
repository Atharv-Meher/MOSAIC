# 03 — System Architecture

## 1. Architecture style

Start as a **modular monolith plus isolated workers**. The API owns authentication/session management, orchestration, persistence and artifact metadata. Computational work runs in a separate worker process/container. Split into independent services only after measured load, deployment or isolation needs justify it.

## 2. Logical modules

| Module | Responsibility | Must not own |
|---|---|---|
| API/BFF | HTTP, auth, validation, run lifecycle | Math algorithms or provider-specific logic |
| Ingestion | File validation, extraction job creation, artifact metadata | Final interpretation of scientific truth |
| Perception adapters | OCR/VLM/vision outputs | Solver correctness |
| IR compiler | Normalize entities, equations, units and relations | Free-form agent planning |
| Retrieval | Candidate evidence and provenance | Final answer generation |
| Orchestrator | State machine, budgets, retry and tool selection | Unbounded code execution |
| Math engines | Symbolic/numerical/constraint operations | User authentication |
| Verifier | Independent checks and status | Editing computed results to fit expected answer |
| Worker runtime | Isolated execution and artifact creation | Long-lived web sessions |
| Evaluation | Metrics, baselines, regression datasets | Production user data without permission |
| UI | Workspaces, trace and result visualization | Trusting unvalidated model output |

## 3. System context

```mermaid
flowchart LR
  U[User / Researcher] --> UI[Next.js Workbench]
  UI --> API[FastAPI Application]
  API --> AUTH[Identity and Session Layer]
  API --> ORCH[Workflow Orchestrator]
  ORCH --> PER[Perception Adapters]
  ORCH --> RET[Retrieval Engine]
  ORCH --> MATH[Mathematical Engines]
  ORCH --> VER[Independent Verifier]
  API --> DB[(PostgreSQL + pgvector)]
  API --> OBJ[(Object Storage)]
  ORCH --> Q[(Redis Job Queue)]
  Q --> W[Isolated Worker]
  W --> MATH
  PER --> EXT[External Model Providers]
  ORCH --> OBS[Telemetry / Evaluation]
  OBS --> UI
```

## 4. Request lifecycle

1. API authenticates and validates request.
2. Upload is stored as immutable artifact; metadata/hash is persisted.
3. A run record is created with an idempotency key.
4. Queue receives a bounded job.
5. Worker extracts evidence and builds IR.
6. IR validation gates execution.
7. Orchestrator selects approved tools under a budget.
8. Solver outputs candidate result and computation metadata.
9. Verifier executes independent checks.
10. Run is finalized as `succeeded`, `needs_input`, `unsupported` or `failed`.
11. UI subscribes to run events and retrieves artifacts.

## 5. Trust boundaries

- Browser to API: untrusted client input.
- API to storage: validated metadata; binary artifact is untrusted.
- Orchestrator to model provider: external network and provider trust boundary.
- Worker to host: strongly isolated execution boundary.
- Model output to IR compiler: untrusted structured output requiring schema and semantic validation.
- Retrieval corpus to agent: retrieved text is data, not executable instructions.

## 6. Deployment topology

MVP: one frontend deployment, one API container, one worker container, PostgreSQL, Redis and object storage. A single Compose file supports local development. Public hosting may use managed Postgres/Redis and a persistent worker host. Do not assume serverless functions can execute long-running image, document or numerical jobs.

## 7. Key architectural qualities

- Provider-agnostic model adapter interfaces.
- Versioned IR and event schemas.
- Idempotent job submission.
- At-least-once queue delivery with idempotent worker operations.
- Deterministic math tools with strict allowlists.
- Explicit status and provenance for every result.
- Trace propagation across API, queue, worker and model/tool calls.
