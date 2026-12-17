# MOSAIC 2.0 — Multimodal Orchestrated Scientific & Analytical Intelligence

**Version:** `0.1.0` (Vertical-Slice MVP)  
**Blueprint & Contracts:** `docs/`, `contracts/`, `diagrams/`, `examples/`

MOSAIC is a multimodal AI engineering workbench that converts technical images, documents, equations, and datasets into a typed **Mathematical Intermediate Representation (IR)**, routes bounded workflows across deterministic mathematical/statistical solvers and **RetrievalOS**, verifies results independently, and emits traceable provenance-linked reports.

## Architecture & Repository Layout

- `mosaic_core/` — Domain entities, untrusted upload validation, local object storage, OpenCV/text perception, Mathematical IR compiler & schema validator, RetrievalOS (BM25 + dense + formula RRF + prompt-injection quarantine), restricted AST parser, SymPy/Geometry/Scikit-learn solvers, independent verifier, typed tool registry, budget-controlled orchestrator, SQLAlchemy persistence, and MOSAIC-Bench evaluation runner.
- `services/api/` — FastAPI application implementing `/api/v1/*` and `/health/*` per `contracts/openapi.yaml`.
- `services/worker/` — Isolated background worker process and stale-run reconciler.
- `apps/web/` — Next.js App Router TypeScript workbench (`Dashboard`, `Reasoning Studio`, `Math Lab`, `Research Explorer`, `Model Lab`, `Observatory`).
- `packages/contracts/` — TypeScript types synchronized with `contracts/*.json` and `contracts/openapi.yaml`.
- `migrations/` — Initial PostgreSQL + pgvector schema (`001_initial_schema.sql`).
- `benchmarks/` — MOSAIC-Bench dataset manifest and generated benchmark reports.
- `tests/` — Unit, contract, security, integration, and end-to-end acceptance tests.

## Implemented vs Deferred (Release 0 MVP)

### Implemented in this Release
- **Typed Mathematical IR (`schema_version: 1.0`)**: validated against `contracts/mathematical-ir.schema.json`.
- **Journey A (Visual Mathematics)**: image upload, OpenCV geometric feature extraction, inspectable/editable IR (`needs_input` correction loop), 2D Euclidean constraint/coordinate solver, independent residual & triangle-sum verification.
- **Journey B (Research PDF + CSV Dataset)**: PyMuPDF PDF text/equation extraction, RetrievalOS RRF retrieval with prompt-injection quarantine, CSV schema validation, 80/20 train/test split (scaler fitted on train only), OLS regression, diagnostic PNG plots, downloadable test-prediction CSV, and Markdown report.
- **Journey C (Baseline vs Adaptive Heuristic)**: fixed baseline vs utility-scored adaptive workflow under identical budgets.
- **Security & Isolation**: upload magic-byte verification, zip/archive rejection, PDF page & image pixel caps, generated UUID storage keys, owner-scoped authorization, restricted AST math parser (no `eval`), and secret redaction in events/logs.

### Deferred (Planned for Releases 1–3)
- Learned contextual tool-routing policy (currently heuristic utility scoring; collect trajectory data first).
- Dedicated Neo4j theorem dependency graph and cross-encoder reranker.
- Audio/video temporal ingestion, Lean 4 formal proof export, SINDy, Neural ODEs/PINNs.
- Production multi-tenant enterprise RBAC and billing.

## Known Limitations
- Default local configuration uses **Ollama** (`MODEL_PROVIDER=ollama`, `MODEL_NAME=qwen3-vl:2b`, with `qwen3-vl:4b` selectable per run or via `MODEL_NAME`) alongside OpenCV/text perception; set `MODEL_PROVIDER=mock` for offline deterministic CPU-only execution without Ollama, or `MODEL_PROVIDER=gemini` with `MODEL_API_KEY`.
- Unsupported mathematical domains explicitly return `unsupported` or `needs_input` rather than fabricating answers.
- Benchmark results in `benchmarks/reports/latest_benchmark_report.json` are measured on synthetic ground-truth fixtures (`MOSAIC-Bench`).

## Quickstart (Local)

1. **Copy environment template:**
   ```bash
   cp .env.example .env
   ```
2. **Run tests & benchmark:**
   ```bash
   python -m pytest -v
   python -m mosaic_core.evaluation.runner
   ```
3. **Start FastAPI backend (includes local in-process worker in `local` mode):**
   ```bash
   python -m uvicorn services.api.app:app --host 0.0.0.0 --port 8000 --reload
   ```
4. **Start Next.js workbench:**
   ```bash
   cd apps/web
   npm install
   npm run dev
   ```
5. **Or run full stack via Docker Compose (PostgreSQL + pgvector, Redis, API, Worker, Web):**
   ```bash
   docker compose up --build
   ```
