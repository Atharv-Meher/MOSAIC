# 01 — Product Requirements Document (PRD)

## 1. Product summary

MOSAIC is a browser-based multimodal reasoning workbench. It accepts technical inputs, constructs a typed representation, selects appropriate tools and produces evidence-linked, computationally checked outputs.

## 2. User journeys

### Journey A — Visual mathematics

1. User creates a workspace and uploads a diagram/image plus question.
2. System validates file type/size and creates an immutable input artifact.
3. Perception extracts text, symbols, objects, points and candidate relationships.
4. User can correct low-confidence entities/relations.
5. Compiler creates a versioned Mathematical IR.
6. Solver proposes a result using symbolic or numerical methods.
7. Verifier runs independent checks.
8. UI shows the original image, overlays, IR, derivation, checks and result.

### Journey B — Research document plus dataset

1. User uploads a PDF and CSV.
2. System extracts page text/tables and validates the dataset schema.
3. Retrieval finds relevant equations, assumptions and definitions from the supplied source corpus.
4. Analysis plan selects descriptive statistics, regression or another supported operation.
5. Execution runs in a bounded worker.
6. Evaluation records metrics, plots, seeds and software versions.
7. Report links each claim to a page/table or dataset column and distinguishes observation from inference.

### Journey C — Adaptive reasoning comparison

1. User selects a benchmark case and execution budget.
2. System runs a deterministic fixed baseline.
3. System runs the adaptive controller using the same budget and input.
4. Both runs are scored against the same ground truth/checkers.
5. UI compares correctness, verification, latency, tool calls and estimated cost.

## 3. Functional requirements

Priority: P0 = required for MVP; P1 = next release; P2 = research extension.

| ID | Priority | Requirement | Acceptance condition |
|---|---|---|---|
| FR-001 | P0 | Create workspace and analysis run | Workspace and run IDs are returned and persisted |
| FR-002 | P0 | Upload image, PDF and CSV | Supported files are validated; rejected files have actionable errors |
| FR-003 | P0 | Extract text and image evidence | Every extracted item records source artifact and location where available |
| FR-004 | P0 | Create typed Mathematical IR | JSON validates against the published schema and has a version |
| FR-005 | P0 | Symbolic computation | Supported expressions execute through allow-listed SymPy operations |
| FR-006 | P0 | Numerical computation | Supported fitting/optimization tasks execute with declared bounds and seeds |
| FR-007 | P0 | Evidence retrieval | Results include source IDs, rank and retrieval method |
| FR-008 | P0 | Workflow orchestration | Each run has persisted states and bounded retries |
| FR-009 | P0 | Independent checks | Result includes pass/fail/not-applicable checks with details |
| FR-010 | P0 | Traceability | User can inspect events, tool calls, durations and output artifacts |
| FR-011 | P0 | Reproducible report | Report includes inputs, configuration, versions, seeds, metrics and limitations |
| FR-012 | P0 | Deployment and health checks | Public frontend and API are reachable; readiness checks dependencies |
| FR-013 | P1 | Formula/theorem index | Structured expression search and theorem metadata |
| FR-014 | P1 | Learned tool router | Trained policy outperforms or matches heuristic baseline under defined budget |
| FR-015 | P1 | Model training/evaluation UI | MLflow runs and model artifacts are browsable |
| FR-016 | P1 | Video/audio ingestion | Time-aligned events and extracted observations |
| FR-017 | P2 | Lean formal verification | Formalizable proof obligations are exported and kernel-checked |
| FR-018 | P2 | Neural scientific models | Neural ODE/PINN/operator experiments with held-out evaluation |

## 4. Non-functional requirements

| ID | Category | Requirement / target |
|---|---|---|
| NFR-001 | Reliability | API errors are structured; a failed tool does not silently become a successful answer |
| NFR-002 | Reproducibility | Every run stores code version, model/provider, parameters, seed and artifact hashes |
| NFR-003 | Security | Uploaded files are treated as untrusted; generated code never runs in the API process |
| NFR-004 | Isolation | Execution worker has CPU, memory, wall-time and filesystem limits |
| NFR-005 | Observability | Every run has a trace ID and structured event timeline |
| NFR-006 | Cost control | Configurable per-run token, tool-call and wall-clock budgets |
| NFR-007 | Maintainability | Domain logic is independent of specific model provider and web framework |
| NFR-008 | Performance | UI remains responsive while long-running analysis executes asynchronously |
| NFR-009 | Accessibility | Keyboard-operable controls, readable mathematical notation and error states |
| NFR-010 | Privacy | Inputs are retained only under stated retention policy; secrets are never logged |

## 5. MVP acceptance scenarios

**AC-1:** Upload a supported geometry diagram, extract at least points/lines/relations, allow manual correction, produce a constraint system and solve a known case with independent substitution checks.

**AC-2:** Upload a small CSV and a PDF containing a methodology/equation. Validate columns, fit a supported baseline model, calculate metrics and generate plots with source provenance.

**AC-3:** Run a baseline and an adaptive workflow over the same fixture. Display tool choices, failed steps, final verification status, latency and operation count.

**AC-4:** Kill a worker during an analysis. The run is marked failed or retryable; no partial result is reported as verified.

**AC-5:** Submit a malformed or oversized upload. It is rejected before parsing and the error is visible to the user.

## 6. Product boundaries

The MVP supports a narrow set of mathematical/analysis operations. Unsupported problem types must produce `unsupported` or `needs_clarification`, not fabricated solutions. The product must show a verification label, not a generic confidence badge, when a check is available.
