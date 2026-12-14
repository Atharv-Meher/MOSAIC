# 06 — Agent Runtime and Orchestration

## 1. Design objective

The agent runtime coordinates a bounded sequence of typed operations. It should not depend on free-form autonomous agent conversations. Every step is a state transition with declared inputs, outputs, budgets and failure policy.

## 2. Workflow state

```mermaid
stateDiagram-v2
  [*] --> ACCEPTED
  ACCEPTED --> INGESTING
  INGESTING --> PERCEIVING
  PERCEIVING --> IR_VALIDATION
  IR_VALIDATION --> NEEDS_INPUT: ambiguity / low confidence
  NEEDS_INPUT --> IR_VALIDATION: user correction
  IR_VALIDATION --> PLANNING: valid
  PLANNING --> RETRIEVING
  RETRIEVING --> EXECUTING
  EXECUTING --> VERIFYING
  VERIFYING --> REPLANNING: failed check / budget remains
  REPLANNING --> RETRIEVING
  VERIFYING --> SUCCEEDED: checks pass or limitations explicit
  VERIFYING --> UNSUPPORTED: no safe supported method
  INGESTING --> FAILED: invalid file / infrastructure error
  PERCEIVING --> FAILED: unrecoverable extraction error
  EXECUTING --> FAILED: tool failure / budget exhausted
  SUCCEEDED --> [*]
  UNSUPPORTED --> [*]
  FAILED --> [*]
```

## 3. Typed tool contract

Every tool exposes:

- Stable `tool_name` and `tool_version`.
- JSON input schema and output schema.
- Required permissions.
- Estimated cost/latency class.
- Timeout and resource limits.
- Idempotency behavior.
- Failure codes.
- Deterministic/reproducible flag.
- Whether output can be independently verified.

Example tools: `extract_image_regions`, `parse_equation`, `retrieve_evidence`, `solve_symbolic`, `fit_regression`, `solve_constraints`, `plot_result`, `verify_substitution`, `generate_report`.

## 4. Agent roles

Roles are logical responsibilities, not necessarily separate LLM instances:

- Supervisor/planner: decomposes task and chooses workflow.
- Perception: converts media to candidate observations.
- Retrieval controller: obtains evidence.
- Computation planner: chooses deterministic method.
- Execution worker: invokes approved tools.
- Verifier: performs independent checks.
- Reporter: compiles evidence-backed result.

A single model can perform multiple roles in the MVP. Keep deterministic operations in code.

## 5. Adaptive controller

Initial heuristic score:

`utility(action) = expected_quality_gain - lambda*cost - mu*latency - nu*risk`

The MVP logs estimates and outcomes but does not claim the policy is learned. Later, train a contextual policy from trajectory data and compare it with the heuristic and fixed pipeline using identical budgets.

## 6. Budget policy

Each run defines limits for:

- wall-clock seconds;
- total model calls;
- total tool calls;
- input/output tokens where provider data is available;
- maximum retrieval iterations;
- maximum retry count;
- CPU, memory and output artifact size.

Budgets are decremented centrally. Tools cannot increase their own budget.

## 7. Human-in-the-loop

Require user confirmation for ambiguous extracted constraints, destructive actions, expensive workloads and any operation that writes to external systems. In MOSAIC, solvers are read-only with respect to user inputs; generated artifacts are separate outputs.

## 8. Failure handling

- Retry only transient and idempotent operations.
- Never retry malformed input without changing it.
- Preserve failed tool output and error code in the trace.
- A verifier failure routes to a bounded alternative method or results in `needs_input`/`unsupported`.
- Do not convert timeouts into successful partial results.
