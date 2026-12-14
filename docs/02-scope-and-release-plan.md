# 02 — Scope and Release Plan

## Release 0 — 40-hour vertical-slice MVP

### Included

- Next.js workbench with project/run history.
- FastAPI backend and typed request/response models.
- Image, PDF and CSV upload with size/type limits.
- VLM/OCR adapter for extraction; model calls are provider-neutral.
- Typed Mathematical IR for equations, variables, units, geometric primitives and relations.
- Supported SymPy operations and bounded SciPy fitting/optimization.
- Small evidence index for supplied PDF/text and formula metadata.
- Stateful workflow with a fixed baseline and heuristic adaptive route.
- Independent symbolic substitution/residual checks.
- Structured trace, run metrics and downloadable report.
- Docker Compose for local development and a public deployment topology.

### Excluded from release 0

- General theorem proving.
- Broad arbitrary audio/video reasoning.
- Training/fine-tuning a VLM.
- Learned adaptive policy (collect data first).
- Full graph database/Neo4j deployment.
- Multi-tenant enterprise RBAC and billing.
- GPU kernel optimization or custom inference runtime.
- Production guarantee for arbitrary mathematical domains.

## Release 1 — Retrieval and evaluation depth

- Separate formula, theorem, text, table and visual-region retrieval.
- Expression normalization and AST similarity.
- Cross-encoder or learned reranking where justified.
- Dataset-based retrieval evaluation and failure taxonomy.
- MLflow experiment comparison and model registry.
- Langfuse/OpenTelemetry traces and token/cost accounting.
- Improved evidence sufficiency and abstention.

## Release 2 — Learned routing and model engineering

- Collect tool outcome trajectories.
- Train task classifier and tool-selection policy.
- Calibrate quality/cost/latency estimates.
- Compare heuristic, supervised and contextual-bandit policies.
- Add LoRA fine-tuning for one narrow extraction task only if labelled data supports it.
- Add model fallback, caching and inference benchmarks.

## Release 3 — Advanced mathematical and multimodal systems

- Lean 4 export/checking for supported proof obligations.
- Audio/video event extraction with timestamped provenance.
- SINDy and symbolic regression.
- Neural ODE/PINN/Fourier Neural Operator research modules.
- Graph-based theorem/dependency retrieval.
- Optional JAX/C++ accelerated compute paths.

## Scope control rules

1. A feature enters MVP only if it supports one of AC-1, AC-2 or AC-3.
2. Every model/framework must have an identified responsibility and an evaluation metric.
3. No new infrastructure is added solely for résumé keyword coverage.
4. The complete target architecture is documented, but only a narrow, functioning vertical slice is shipped first.
5. Maintain a `deferred` label for advanced features; never represent a designed feature as implemented.
