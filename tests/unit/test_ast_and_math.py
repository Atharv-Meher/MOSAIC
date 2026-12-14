"""Unit tests for safe AST parser, symbolic/geometry/statistics solvers, and independent verifier."""

from __future__ import annotations

import io
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest

from mosaic_core.domain.errors import SecurityViolationError, ValidationError
from mosaic_core.domain.models import VerificationStatus
from mosaic_core.math.ast_parser import parse_safe_equation, parse_safe_expression
from mosaic_core.math.geometry import GeometrySolver
from mosaic_core.math.statistics import StatisticsSolver
from mosaic_core.math.symbolic import SymbolicSolver
from mosaic_core.verification.verifier import verify_solution


def test_ast_parser_blocks_unsafe_expressions() -> None:
    with pytest.raises((SecurityViolationError, ValidationError)):
        parse_safe_expression("__import__('os').system('echo hi')")
    with pytest.raises(SecurityViolationError):
        parse_safe_expression("x**99999")
    with pytest.raises(ValidationError):
        parse_safe_expression("eval('1+1')")
    deep = "(((((" * 10 + "x" + ")))))" * 10
    # Valid parentheses don't exceed AST depth, but deeply nested ops do:
    deep_ops = "+".join(["1"] * 30)
    with pytest.raises(SecurityViolationError):
        parse_safe_expression(deep_ops)


def test_symbolic_algebra_and_verification() -> None:
    ir = {
        "schema_version": "1.0",
        "problem_id": str(uuid4()),
        "domain": "algebra",
        "variables": [{"id": "x", "symbol": "x"}, {"id": "y", "symbol": "y"}],
        "expressions": [
            {"id": "e1", "latex": "x + y = 10", "normalized": "x + y = 10", "expression_type": "equation"},
            {"id": "e2", "latex": "x - y = 2", "normalized": "x - y = 2", "expression_type": "equation"},
        ],
        "entities": [],
        "relations": [],
        "constraints": [],
        "assumptions": [],
        "unknowns": ["x", "y"],
        "evidence_refs": [],
        "validation": {"status": "valid", "issues": []},
    }
    solver = SymbolicSolver()
    out = solver.solve(ir)
    assert out["status"] == "solved"
    sol = out["solutions"][0]
    assert sol["x"]["numeric"] == pytest.approx(6.0)
    assert sol["y"]["numeric"] == pytest.approx(4.0)

    checks = verify_solution(problem_ir=ir, solver_output=out)
    assert any(c.check_type == "substitution" and c.status == VerificationStatus.PASSED for c in checks)


def test_calculus_diff_and_integrate_verification() -> None:
    solver = SymbolicSolver()
    ir_diff = {
        "domain": "calculus",
        "expressions": [{"id": "e1", "latex": "x^3 + 2*x", "normalized": "x**3 + 2*x"}],
        "unknowns": ["x"],
        "_instruction": "Find the derivative of x^3 + 2*x",
    }
    out_diff = solver.solve(ir_diff)
    assert out_diff["status"] == "solved"
    checks_diff = verify_solution(problem_ir=ir_diff, solver_output=out_diff)
    assert checks_diff[0].status == VerificationStatus.PASSED

    ir_int = {
        "domain": "calculus",
        "expressions": [{"id": "e1", "latex": "3*x^2 + 4*x", "normalized": "3*x**2 + 4*x"}],
        "unknowns": ["x"],
        "_instruction": "Compute the integral of 3*x^2 + 4*x",
    }
    out_int = solver.solve(ir_int)
    assert out_int["status"] == "solved"
    checks_int = verify_solution(problem_ir=ir_int, solver_output=out_int)
    assert checks_int[0].status == VerificationStatus.PASSED


def test_geometry_exact_and_noisy_constraints() -> None:
    solver = GeometrySolver()
    ir = {
        "domain": "geometry",
        "entities": [
            {"id": "A", "type": "point", "label": "A", "geometry": {"coordinate_frame": "cartesian_2d", "x": 0.0, "y": 0.0}},
            {"id": "B", "type": "point", "label": "B", "geometry": {"coordinate_frame": "cartesian_2d", "x": 3.0, "y": 0.0}},
            {"id": "C", "type": "point", "label": "C", "geometry": {"coordinate_frame": "cartesian_2d", "x": 0.0, "y": 4.0}},
        ],
        "constraints": [
            {"id": "c1", "expression": "(x_A-x_B)^2+(y_A-y_B)^2 - 9", "sense": "eq", "tolerance": 1e-6}
        ],
        "unknowns": ["angle_BAC", "length_BC"],
    }
    out = solver.solve(ir)
    assert out["status"] == "solved"
    sol = out["solutions"][0]
    assert sol["lengths"]["length_BC"] == pytest.approx(5.0)
    assert sol["angles_deg"]["angle_BAC"] == pytest.approx(90.0)
    checks = verify_solution(problem_ir=ir, solver_output=out)
    assert all(c.status in (VerificationStatus.PASSED, VerificationStatus.NOT_APPLICABLE) for c in checks)


def test_statistics_regression_and_split_reproduction() -> None:
    rng = np.random.default_rng(7)
    x = np.linspace(1.0, 20.0, 50)
    y = 3.2 * x - 4.5 + rng.normal(0.0, 0.1, size=50)
    csv_bytes = pd.DataFrame({"x": x, "y": y}).to_csv(index=False).encode("utf-8")

    ir = {"domain": "statistics", "_csv_bytes": csv_bytes, "_seed": 42}
    solver = StatisticsSolver()
    out = solver.solve(ir)
    assert out["status"] == "solved"
    reg = out["solutions"][0]["regression"]
    assert reg["coefficients"]["x"] == pytest.approx(3.2, abs=0.1)
    assert reg["intercept"] == pytest.approx(-4.5, abs=0.3)
    assert out["_artifacts"]["plot_png"] is not None
    assert out["_artifacts"]["table_csv"] is not None

    checks = verify_solution(problem_ir=ir, solver_output=out)
    assert any(c.check_type == "numerical_reproduction" and c.status == VerificationStatus.PASSED for c in checks)
