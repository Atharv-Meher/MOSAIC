# 07 — Mathematical and Computational Engine

## 1. Supported MVP domains

- Algebraic equations and expressions.
- Basic calculus operations.
- Linear algebra operations.
- 2D Euclidean geometry constraints.
- Descriptive statistics, regression and bounded nonlinear fitting.

Unsupported operations return a typed `unsupported` response. Never silently route an arbitrary expression to unrestricted Python execution.

## 2. Execution interface

All solvers implement a common interface:

```python
class Solver:
    name: str
    version: str

    def supports(self, problem_ir: dict) -> bool: ...
    def solve(self, problem_ir: dict, budget: dict) -> dict: ...
    def validate_input(self, problem_ir: dict) -> list[dict]: ...
```

The actual implementation should use typed Pydantic models and domain-specific modules; the pseudocode only defines the boundary.

## 3. Geometry engine

Represent points as coordinate variables, lines/circles as typed entities and geometric statements as constraints. Examples:

- Collinearity: `(B-A) cross (C-A) = 0`.
- Perpendicularity: `(B-A) dot (D-C) = 0`.
- Parallelism: `(B-A) cross (D-C) = 0`.
- Equal length: `||A-B||^2 - ||C-D||^2 = 0`.
- Point on circle: `(x-h)^2 + (y-k)^2 - r^2 = 0`.

Use symbolic solving for exact constraints when feasible; use bounded least-squares only for noisy observations. Do not treat pixel geometry as exact unless the problem states it.

## 4. Symbolic engine

- Parse expressions into a restricted AST.
- Normalize commutative operations where safe.
- Reject unsupported functions, huge exponents and pathological expression sizes.
- Use SymPy for algebra, derivatives, integrals, simplification and substitution.
- Do not use `eval` on LLM-produced code or expressions.

## 5. Numerical engine

- SciPy optimization and root solvers with explicit bounds/tolerances.
- Fixed random seeds for stochastic operations where applicable.
- Record solver, version, tolerance, convergence status and residual.
- Check conditioning and report numerical instability.

## 6. Statistical/ML engine

MVP supports descriptive statistics, train/test split, linear regression and selected classification/regression baselines. Record dataset schema, split strategy, seed, preprocessing, metrics and artifacts. Never fit preprocessing on the test set.

## 7. Verification types

- `symbolic_equivalence`: compare normalized expressions or simplify difference to zero.
- `substitution`: substitute candidate solution into original equations.
- `constraint_residual`: calculate residual vector and tolerance.
- `dimensional_consistency`: validate unit dimensions.
- `numerical_reproduction`: repeat computation independently or compare solver implementations.
- `statistical_check`: residual diagnostics and interval coverage where relevant.
- `formal_check`: future Lean/Z3 proof obligation.

## 8. Verification statuses

`passed`, `failed`, `inconclusive`, `not_applicable`. Do not collapse `inconclusive` into `passed`. Every check includes method, tolerance/assumptions, observed value and explanation.

## 9. Research extensions

P1/P2 modules: SINDy, PySR, Bayesian parameter estimation, Monte Carlo, Neural ODEs, PINNs, Fourier Neural Operators, CVXPY optimization and Lean 4 proof checking. Each module requires a separate benchmark and comparison against a conventional baseline.
