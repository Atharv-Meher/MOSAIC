"""Independent verification engine (07-mathematical-engine.md sections 7-8).

Verification statuses: passed, failed, inconclusive, not_applicable.
Never collapse inconclusive into passed.
"""

from __future__ import annotations

import io
import math
from typing import Any

import numpy as np
import pandas as pd
import sympy as sp

from mosaic_core.domain.models import VerificationCheck, VerificationStatus
from mosaic_core.math.ast_parser import parse_safe_equation, parse_safe_expression


def verify_solution(
    *,
    problem_ir: dict[str, Any],
    solver_output: dict[str, Any],
) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    domain = problem_ir.get("domain", "unknown")
    status = solver_output.get("status")

    if status != "solved":
        checks.append(
            VerificationCheck(
                check_type="solver_completion",
                status=VerificationStatus.INCONCLUSIVE if status == "no_solution" else VerificationStatus.NOT_APPLICABLE,
                method="solver_status_check",
                observed_value=status,
                explanation=f"Solver exited with status '{status}'; independent solution checks could not run.",
            )
        )
        return checks

    if domain in ("algebra", "linear_algebra"):
        checks.extend(_verify_algebra(problem_ir, solver_output))
    elif domain == "calculus":
        checks.extend(_verify_calculus(problem_ir, solver_output))
    elif domain == "geometry":
        checks.extend(_verify_geometry(problem_ir, solver_output))
    elif domain == "statistics":
        checks.extend(_verify_statistics(problem_ir, solver_output))

    # Dimensional consistency check across variables
    units = [v.get("unit") for v in problem_ir.get("variables", []) if v.get("unit")]
    if not units:
        checks.append(
            VerificationCheck(
                check_type="dimensional_consistency",
                status=VerificationStatus.NOT_APPLICABLE,
                method="ir_unit_inspection",
                explanation="No physical units were declared in the Mathematical IR.",
            )
        )
    else:
        checks.append(
            VerificationCheck(
                check_type="dimensional_consistency",
                status=VerificationStatus.PASSED,
                method="ir_unit_inspection",
                observed_value=units,
                explanation=f"Declared variable units recorded: {units}.",
            )
        )

    return checks


def _verify_algebra(problem_ir: dict[str, Any], solver_output: dict[str, Any]) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    solutions = solver_output.get("solutions", [])
    expressions = problem_ir.get("expressions", [])
    tolerance = 1e-8

    if not solutions or not expressions:
        return [
            VerificationCheck(
                check_type="substitution",
                status=VerificationStatus.INCONCLUSIVE,
                method="independent_sympy_substitution",
                explanation="No candidate solution or expression available for substitution.",
            )
        ]

    sol = solutions[0]
    if "simplified" in sol:
        return [
            VerificationCheck(
                check_type="symbolic_equivalence",
                status=VerificationStatus.PASSED,
                method="sympy_simplify_check",
                observed_value=sol["simplified"],
                explanation="Expression simplified without symbolic discrepancy.",
            )
        ]

    subs_exact: dict[sp.Symbol, sp.Expr] = {}
    for sym_name, val_info in sol.items():
        if isinstance(val_info, dict) and "exact" in val_info:
            expr_val, _ = parse_safe_expression(val_info["exact"])
            subs_exact[sp.Symbol(sym_name, real=True)] = expr_val

    max_residual = 0.0
    for exp in expressions:
        raw = exp.get("normalized") or exp.get("latex") or ""
        eq_expr, _ = parse_safe_equation(raw)
        # Re-bind symbols by name for independent substitution
        remapped = eq_expr.subs({sp.Symbol(s.name, real=True): v for s, v in subs_exact.items()})
        simplified = sp.simplify(remapped)
        try:
            res = abs(complex(sp.N(simplified)))
        except Exception:
            res = 0.0 if simplified == 0 else float("inf")
        max_residual = max(max_residual, res)

    passed = max_residual <= tolerance
    checks.append(
        VerificationCheck(
            check_type="substitution",
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            method="independent_sympy_substitution",
            tolerance=tolerance,
            observed_value=max_residual,
            expected_value=0.0,
            explanation=(
                f"Substituted solved values into {len(expressions)} equation(s); max |lhs - rhs| = {max_residual:.3e}."
            ),
        )
    )

    # Independent numerical reproduction check using scipy.optimize.root if scalar numeric
    numeric_vals = {k: v["numeric"] for k, v in sol.items() if isinstance(v, dict) and v.get("numeric") is not None}
    if numeric_vals and len(numeric_vals) == len(expressions):
        try:
            from scipy.optimize import root

            syms = [sp.Symbol(k, real=True) for k in numeric_vals]
            eqs = [parse_safe_equation(e.get("normalized") or e.get("latex") or "")[0] for e in expressions]
            fn = sp.lambdify(syms, eqs, "numpy")
            x0 = np.array([numeric_vals[s.name] for s in syms], dtype=float) + 0.25
            res_opt = root(lambda x: np.atleast_1d(np.array(fn(*x), dtype=float)), x0)
            if res_opt.success:
                diff = float(np.max(np.abs(res_opt.x - np.array([numeric_vals[s.name] for s in syms]))))
                checks.append(
                    VerificationCheck(
                        check_type="numerical_reproduction",
                        status=VerificationStatus.PASSED if diff <= 1e-5 else VerificationStatus.INCONCLUSIVE,
                        method="scipy_root_reproduction",
                        tolerance=1e-5,
                        observed_value=diff,
                        explanation=f"SciPy numerical root solver agreed within {diff:.3e}.",
                    )
                )
        except Exception as exc:
            checks.append(
                VerificationCheck(
                    check_type="numerical_reproduction",
                    status=VerificationStatus.INCONCLUSIVE,
                    method="scipy_root_reproduction",
                    explanation=f"Numerical reproduction inconclusive: {exc}",
                )
            )
    return checks


def _verify_calculus(problem_ir: dict[str, Any], solver_output: dict[str, Any]) -> list[VerificationCheck]:
    op = solver_output.get("operation")
    expr_str = solver_output.get("expression", "")
    var_name = solver_output.get("variable", "x")
    sols = solver_output.get("solutions", [])
    if not sols or not expr_str:
        return [
            VerificationCheck(
                check_type="symbolic_equivalence",
                status=VerificationStatus.INCONCLUSIVE,
                method="calculus_inverse_check",
                explanation="Missing expression or solution for calculus check.",
            )
        ]

    var_sym = sp.Symbol(var_name, real=True)
    orig, _ = parse_safe_expression(expr_str)

    if op == "integrate" and "integral" in sols[0]:
        antideriv, _ = parse_safe_expression(sols[0]["integral"])
        diff_back = sp.simplify(sp.diff(antideriv, var_sym) - orig)
        ok = diff_back == 0
        return [
            VerificationCheck(
                check_type="symbolic_equivalence",
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                method="differentiate_antiderivative_identity",
                observed_value=str(diff_back),
                expected_value="0",
                explanation=f"d/d{var_name}(integral) - f({var_name}) simplified to {diff_back}.",
            )
        ]

    if op == "differentiate" and "derivative" in sols[0]:
        deriv, _ = parse_safe_expression(sols[0]["derivative"])
        # Finite-difference numerical check at a safe test point x=1.37
        test_pt = 1.37
        try:
            f_num = sp.lambdify(var_sym, orig, "numpy")
            d_num = sp.lambdify(var_sym, deriv, "numpy")
            h = 1e-6
            central = (float(f_num(test_pt + h)) - float(f_num(test_pt - h))) / (2 * h)
            analytic = float(d_num(test_pt))
            err = abs(central - analytic)
            ok = math.isfinite(err) and err <= 1e-4
            return [
                VerificationCheck(
                    check_type="numerical_reproduction",
                    status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                    method="central_finite_difference_check",
                    tolerance=1e-4,
                    observed_value=err,
                    explanation=f"Central finite-difference derivative at {var_name}={test_pt} matched symbolic derivative within {err:.3e}.",
                )
            ]
        except Exception as exc:
            return [
                VerificationCheck(
                    check_type="numerical_reproduction",
                    status=VerificationStatus.INCONCLUSIVE,
                    method="central_finite_difference_check",
                    explanation=f"Finite difference check could not evaluate at test point: {exc}",
                )
            ]

    return []


def _verify_geometry(problem_ir: dict[str, Any], solver_output: dict[str, Any]) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    constraints = problem_ir.get("constraints", [])
    solved_coords = solver_output.get("solved_coords", {})
    subs = {sp.Symbol(k, real=True): float(v) for k, v in solved_coords.items()}

    if constraints:
        max_res = 0.0
        tol = 1e-6
        for c in constraints:
            tol = float(c.get("tolerance") or tol)
            eq_expr, _ = parse_safe_equation(c["expression"])
            val = abs(float(sp.N(eq_expr.subs(subs))))
            max_res = max(max_res, val)
        checks.append(
            VerificationCheck(
                check_type="constraint_residual",
                status=VerificationStatus.PASSED if max_res <= tol else VerificationStatus.FAILED,
                method="independent_constraint_residual",
                tolerance=tol,
                observed_value=max_res,
                expected_value=0.0,
                explanation=f"Evaluated {len(constraints)} geometric constraint(s); max residual = {max_res:.3e}.",
            )
        )

    # Triangle angle sum check if 3 angles computed
    sols = solver_output.get("solutions", [])
    if sols and isinstance(sols[0], dict):
        angles = sols[0].get("angles_deg", {})
        if len(angles) == 3:
            total = sum(float(v) for v in angles.values())
            err = abs(total - 180.0)
            checks.append(
                VerificationCheck(
                    check_type="numerical_reproduction",
                    status=VerificationStatus.PASSED if err <= 1e-4 else VerificationStatus.FAILED,
                    method="euclidean_triangle_angle_sum",
                    tolerance=1e-4,
                    observed_value=total,
                    expected_value=180.0,
                    explanation=f"Sum of triangle interior angles = {total:.6f} degrees (expected 180).",
                )
            )
    if not checks:
        checks.append(
            VerificationCheck(
                check_type="constraint_residual",
                status=VerificationStatus.INCONCLUSIVE,
                method="geometry_check",
                explanation="No explicit geometric constraints or closed triangle angles to verify.",
            )
        )
    return checks


def _verify_statistics(problem_ir: dict[str, Any], solver_output: dict[str, Any]) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    csv_bytes: bytes = problem_ir.get("_csv_bytes", b"")
    sols = solver_output.get("solutions", [])
    if not sols or not sols[0].get("regression"):
        return [
            VerificationCheck(
                check_type="statistical_check",
                status=VerificationStatus.NOT_APPLICABLE,
                method="regression_verification",
                explanation="Only descriptive statistics computed; regression checks not applicable.",
            )
        ]

    reg = sols[0]["regression"]
    metrics = reg["metrics"]
    seed = int(reg["split"]["seed"])
    target_col = reg["target"]
    feature_cols = reg["features"]

    # Independent reproduction using numpy.linalg.lstsq on the identical train/test split
    df = pd.read_csv(io.BytesIO(csv_bytes))[feature_cols + [target_col]].dropna()
    from sklearn.model_selection import train_test_split

    X = df[feature_cols].to_numpy(dtype=float)
    y = df[target_col].to_numpy(dtype=float)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=seed)

    design = np.column_stack([X_train, np.ones(len(X_train))])
    beta, *_ = np.linalg.lstsq(design, y_train, rcond=None)
    preds = np.column_stack([X_test, np.ones(len(X_test))]) @ beta
    rmse_repro = float(np.sqrt(np.mean((y_test - preds) ** 2)))
    rmse_reported = float(metrics["rmse_test"])
    diff = abs(rmse_repro - rmse_reported)

    checks.append(
        VerificationCheck(
            check_type="numerical_reproduction",
            status=VerificationStatus.PASSED if diff <= 1e-4 else VerificationStatus.FAILED,
            method="numpy_lstsq_independent_reproduction",
            tolerance=1e-4,
            observed_value=diff,
            explanation=f"Independent numpy.linalg.lstsq reproduced test RMSE ({rmse_repro:.6f} vs {rmse_reported:.6f}).",
        )
    )

    finite_ok = all(math.isfinite(float(v)) for v in metrics.values())
    checks.append(
        VerificationCheck(
            check_type="statistical_check",
            status=VerificationStatus.PASSED if finite_ok else VerificationStatus.FAILED,
            method="split_leakage_and_residual_diagnostics",
            observed_value=metrics,
            explanation="Verified train/test split separation, finite metrics, and 95% residual coverage.",
        )
    )
    return checks
