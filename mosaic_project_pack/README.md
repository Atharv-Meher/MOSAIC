# MOSAIC 2.0 — Project Blueprint

**Multimodal Orchestrated Scientific & Analytical Intelligence**  
Version: `0.1.0-blueprint` · Status: Architecture baseline · Owner: Project team

MOSAIC is a multimodal AI workbench that converts images, diagrams, documents, equations, tables and datasets into typed intermediate representations; selects suitable retrieval and computational methods; executes tools through a controlled agent runtime; and verifies outputs using deterministic or independently evaluated methods.

> **Positioning:** MOSAIC is not a general chatbot and is not defined by the number of frameworks it integrates. Its technical contribution is the end-to-end pipeline connecting multimodal perception, typed mathematical representations, adaptive tool selection, deterministic computation, evidence provenance and measurable verification.

## Documentation map

| Area | Documents |
|---|---|
| Product definition | [Project charter](docs/00-project-charter.md), [PRD](docs/01-product-requirements.md), [scope and releases](docs/02-scope-and-release-plan.md) |
| Architecture | [Architecture overview](docs/03-architecture.md), [runtime and agents](docs/06-agent-runtime.md), [retrieval](docs/05-retrieval-design.md) |
| Technical design | [Mathematical engine](docs/07-mathematical-engine.md), [model engineering](docs/08-model-engineering.md), [data contracts](docs/04-domain-and-data-contracts.md) |
| Interfaces and data | [API guide](docs/09-api-guide.md), [data model](docs/10-data-model.md), [data governance](docs/11-data-governance-and-lineage.md), `contracts/` |
| Quality and operations | [Testing](docs/12-testing-strategy.md), [evaluation](docs/13-evaluation-benchmark.md), [security](docs/14-security-threat-model.md), [operations](docs/15-observability-and-runbooks.md), [deployment](docs/16-deployment.md) |
| Delivery and research | [UX specification](docs/17-ux-specification.md), [research plan](docs/18-research-plan.md), [40-hour implementation plan](docs/20-40-hour-implementation-plan.md), [risk register](docs/21-risk-register.md) |
| Governance | [ADRs](docs/19-architecture-decisions.md), [repository structure](docs/22-repository-structure.md), [glossary](docs/23-glossary.md), [references](docs/24-references.md), [traceability](docs/25-requirements-traceability.md), [development standards](docs/26-development-standards.md), [privacy and retention](docs/27-privacy-and-data-retention.md), [release checklist](docs/28-release-checklist.md) |
| Visual diagrams | `diagrams/*.mmd` and [diagram index](diagrams/README.md) |
| Templates | `templates/` |

## Read this before coding

1. Read the project charter and scope plan.
2. Treat the 40-hour release as a **vertical-slice MVP**, not the complete target architecture.
3. Implement the contracts before adding agents or model-specific logic.
4. Keep symbolic/numerical computation deterministic and independently testable.
5. Every generated answer must distinguish source evidence, model inference, computation and verification.
6. Record decisions in ADRs. Do not add infrastructure without a concrete requirement.

## MVP promise

A deployed user can submit a mathematical diagram or technical image with text, or upload a small research PDF and CSV. MOSAIC extracts a structured problem representation, runs a bounded retrieval-and-computation workflow, verifies the result where possible, and presents a traceable report with plots and citations to source regions.

The MVP does **not** promise universal mathematical reasoning, autonomous research discovery, broad audio/video understanding, foundation-model training, production multi-tenancy or a fully learned routing policy.

## Suggested entry point

Start with [the 40-hour implementation plan](docs/20-40-hour-implementation-plan.md), then build the mathematical IR and one complete end-to-end test case.
