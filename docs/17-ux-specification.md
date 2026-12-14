# 17 — UX and Interaction Specification

## 1. Information architecture

- Dashboard: recent workspaces, recent runs, example tasks and usage status.
- Workspace: uploaded sources, problems, runs and artifacts.
- Reasoning Studio: problem statement, input attachments, run controls and execution timeline.
- Math Lab: IR tree, equations, constraints, solver selection and plots.
- Research Explorer: evidence results, source pages, formulas and provenance.
- Model Lab: experiment runs, model metrics and artifact versions.
- Observatory: tool traces, latency, cost and verification outcomes.

## 2. Primary screen layout

Three-panel layout:

- Left: source files and problem configuration.
- Center: work area (image/PDF/chart/equation/plot).
- Right: structured IR, execution steps, evidence and verification.

The user must be able to inspect and correct extracted entities before expensive or consequential computation.

## 3. Result presentation

Every final result displays:

- Answer/summary.
- Method used.
- Input assumptions.
- Evidence references.
- Computation details.
- Verification status and individual checks.
- Uncertainty/limitations.
- Run ID, model/tool versions and timestamp.
- Downloadable report and generated plots.

## 4. Status labels

- `Verified`: all applicable configured independent checks passed.
- `Partially verified`: some checks passed; unresolved checks are visible.
- `Inconclusive`: checks could not establish correctness.
- `Needs input`: ambiguity blocks safe execution.
- `Unsupported`: no supported method is available.
- `Failed`: execution failed; partial outputs are not represented as final results.

Do not use generic confidence percentages unless calibrated and documented.

## 5. Accessibility and usability

- Keyboard-accessible upload, navigation and run controls.
- KaTeX/MathJax-compatible equation rendering.
- Color is never the only status indicator.
- Errors explain what the user can change.
- Long workflows can be cancelled.
- Charts have labels, units and downloadable tabular data.
