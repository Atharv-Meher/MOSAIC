"""Solver registry selecting the appropriate mathematical engine."""

from __future__ import annotations

from typing import Any

from mosaic_core.math.geometry import GeometrySolver
from mosaic_core.math.statistics import StatisticsSolver
from mosaic_core.math.symbolic import Solver, SymbolicSolver


def get_solvers() -> list[Solver]:
    return [SymbolicSolver(), GeometrySolver(), StatisticsSolver()]


def select_solver(problem_ir: dict[str, Any]) -> Solver | None:
    for solver in get_solvers():
        if solver.supports(problem_ir):
            return solver
    return None
