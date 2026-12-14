# 22 — Recommended Repository Structure

```text
mosaic/
├── apps/
│   └── web/                       # Next.js App Router
├── services/
│   ├── api/                       # FastAPI application
│   └── worker/                    # Background job process
├── packages/
│   ├── contracts/                 # JSON Schema and generated TS types
│   └── ui/                        # Shared UI components (optional)
├── mosaic_core/
│   ├── domain/                    # Entities, run states, errors
│   ├── ingestion/                 # File validation and parsing
│   ├── perception/                # OCR/VLM/vision adapters
│   ├── ir/                        # Mathematical IR and compiler
│   ├── retrieval/                 # Sparse/dense/formula retrieval
│   ├── orchestration/             # Workflow and budget controller
│   ├── tools/                     # Typed tool registry
│   ├── math/                      # Symbolic, geometry, numerical
│   ├── verification/              # Independent checks
│   ├── models/                    # Training and inference adapters
│   ├── evaluation/                # Metrics, benchmark runner
│   └── observability/             # Tracing and metrics
├── migrations/                    # Database migrations
├── tests/
│   ├── unit/
│   ├── contract/
│   ├── integration/
│   ├── security/
│   └── e2e/
├── benchmarks/
│   ├── datasets/                  # Metadata/manifests, not private data
│   ├── fixtures/
│   ├── baselines/
│   ├── experiments/
│   └── reports/
├── deploy/
│   ├── docker/
│   └── scripts/
├── docs/
├── diagrams/
├── contracts/
├── config/
├── examples/
├── docker-compose.yml
├── Makefile
├── pyproject.toml
├── package.json
├── .env.example
└── README.md
```

## Dependency direction

`apps/services → mosaic_core → domain/contracts`.  
The domain layer must not import FastAPI, LangGraph, provider SDKs or database implementations. Adapters implement interfaces defined by core modules.

## Naming conventions

- Python packages/modules: `snake_case`.
- TypeScript components: `PascalCase`.
- API paths: plural nouns, `/api/v1` prefix.
- Schema versions: semantic major/minor version.
- Benchmark fixtures: stable IDs and documented source/license.
- ADRs: `ADR-NNN-title.md`.
