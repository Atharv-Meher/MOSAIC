"""2D Euclidean Geometry solver: symbolic constraints + coordinate metrics + bounded least-squares."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import sympy as sp
from scipy.optimize import least_squares

from mosaic_core.math.ast_parser import parse_safe_equation


class GeometrySolver:
    name = "geometry_constraint_solver"
    version = f"sympy-{sp.__version__}+scipy"

    def supports(self, problem_ir: dict[str, Any]) -> bool:
        return problem_ir.get("domain") == "geometry"

    def validate_input(self, problem_ir: dict[str, Any]) -> list[dict[str, str]]:
        issues: list[dict[str, str]] = []
        points = [e for e in problem_ir.get("entities", []) if e.get("type") == "point"]
        if len(points) < 2 and not problem_ir.get("constraints"):
            issues.append({"code": "INSUFFICIENT_GEOMETRY", "message": "Need at least 2 points or geometric constraints."})
        return issues

    def solve(self, problem_ir: dict[str, Any], budget: dict[str, Any] | None = None) -> dict[str, Any]:
        entities = problem_ir.get("entities", [])
        constraints = problem_ir.get("constraints", [])
        unknowns = problem_ir.get("unknowns", [])

        # Extract fixed point coordinates if cartesian_2d
        known_points: dict[str, tuple[float, float]] = {}
        symbolic_coords: dict[str, sp.Symbol] = {}
        subs_map: dict[sp.Symbol, float] = {}

        for ent in entities:
            if ent.get("type") != "point":
                continue
            label = ent["id"]
            geom = ent.get("geometry") or {}
            x_val = geom.get("x")
            y_val = geom.get("y")
            sx = sp.Symbol(f"x_{label}", real=True)
            sy = sp.Symbol(f"y_{label}", real=True)
            symbolic_coords[f"x_{label}"] = sx
            symbolic_coords[f"y_{label}"] = sy
            if isinstance(x_val, (int, float)) and isinstance(y_val, (int, float)) and geom.get("coordinate_frame") == "cartesian_2d":
                known_points[label] = (float(x_val), float(y_val))
                subs_map[sx] = float(x_val)
                subs_map[sy] = float(y_val)

        # Solve symbolic constraints if any unknown coordinates remain
        constraint_exprs: list[sp.Expr] = []
        for c in constraints:
            if c.get("sense") == "eq":
                expr, syms = parse_safe_equation(c["expression"])
                constraint_exprs.append(expr)
                symbolic_coords.update(syms)

        free_syms = [s for s in symbolic_coords.values() if s not in subs_map]

        solved_coords = dict(subs_map)
        method = "exact_euclidean_geometry"
        derivation: list[str] = []

        if constraint_exprs and free_syms:
            substituted = [eq.subs(subs_map) for eq in constraint_exprs]
            non_trivial = [eq for eq in substituted if eq != 0]
            if non_trivial:
                sols = sp.solve(non_trivial, free_syms, dict=True)
                if sols:
                    first = sols[0]
                    for sym, val in first.items():
                        try:
                            solved_coords[sym] = float(sp.N(val))
                        except Exception:
                            pass
                    derivation.append(f"Solved {len(non_trivial)} geometric constraint(s) symbolically.")
                else:
                    # Fallback to bounded SciPy least-squares for noisy/overdetermined observations
                    method = "bounded_least_squares_geometry"
                    fn_syms = list(free_syms)
                    lambdas = [sp.lambdify(fn_syms, eq, "numpy") for eq in non_trivial]

                    def residual_fn(vec: np.ndarray) -> np.ndarray:
                        return np.array([float(fn(*vec)) for fn in lambdas], dtype=float)

                    x0 = np.ones(len(fn_syms), dtype=float)
                    res = least_squares(residual_fn, x0, bounds=(-1e4, 1e4), max_nfev=500)
                    for sym, val in zip(fn_syms, res.x):
                        solved_coords[sym] = float(val)
                    derivation.append(
                        f"Solved noisy/nonlinear constraints with bounded SciPy least_squares (cost={res.cost:.3e})."
                    )

        # Rebuild point dictionary from solved_coords
        resolved_points: dict[str, tuple[float, float]] = dict(known_points)
        for ent in entities:
            if ent.get("type") == "point":
                lbl = ent["id"]
                sx = symbolic_coords.get(f"x_{lbl}")
                sy = symbolic_coords.get(f"y_{lbl}")
                if sx in solved_coords and sy in solved_coords:
                    resolved_points[lbl] = (float(solved_coords[sx]), float(solved_coords[sy]))

        if len(resolved_points) < 2 and not constraint_exprs:
            return {
                "status": "needs_input",
                "reason": "Insufficient coordinate or constraint information to uniquely resolve geometry.",
            }

        # Compute lengths and requested angles
        lengths: dict[str, float] = {}
        labels = sorted(resolved_points.keys())
        for i in range(len(labels)):
            for j in range(i + 1, len(labels)):
                a, b = labels[i], labels[j]
                xa, ya = resolved_points[a]
                xb, yb = resolved_points[b]
                dist = math.hypot(xb - xa, yb - ya)
                lengths[f"length_{a}{b}"] = round(dist, 8)
                lengths[f"length_{b}{a}"] = round(dist, 8)

        computed_outputs: dict[str, Any] = {
            "points": {k: {"x": v[0], "y": v[1]} for k, v in resolved_points.items()},
            "lengths": {k: v for k, v in lengths.items() if k[7] < k[8]},
            "angles_deg": {},
        }

        # Compute requested angles plus all triangle angles when 3 points exist (enables angle-sum verification)
        angle_targets = [u for u in unknowns if u.startswith("angle_") and len(u) == 9]
        if len(labels) == 3:
            a, b, c = labels[0], labels[1], labels[2]
            for t in (f"angle_{b}{a}{c}", f"angle_{a}{b}{c}", f"angle_{a}{c}{b}"):
                if t not in angle_targets:
                    angle_targets.append(t)

        for target in angle_targets:
            p1, vertex, p2 = target[-3], target[-2], target[-1]
            if p1 in resolved_points and vertex in resolved_points and p2 in resolved_points:
                vx, vy = resolved_points[vertex]
                u = (resolved_points[p1][0] - vx, resolved_points[p1][1] - vy)
                v = (resolved_points[p2][0] - vx, resolved_points[p2][1] - vy)
                nu, nv = math.hypot(*u), math.hypot(*v)
                if nu > 1e-12 and nv > 1e-12:
                    cos_t = max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (nu * nv)))
                    deg = math.degrees(math.acos(cos_t))
                    computed_outputs["angles_deg"][target] = round(deg, 6)
                    derivation.append(f"Computed {target} = {deg:.4f} degrees via Euclidean dot product.")

        if len(labels) == 3:
            a, b, c = labels[0], labels[1], labels[2]
            xa, ya = resolved_points[a]
            xb, yb = resolved_points[b]
            xc, yc = resolved_points[c]
            area = 0.5 * abs((xb - xa) * (yc - ya) - (xc - xa) * (yb - ya))
            computed_outputs["triangle_area"] = round(area, 8)
            derivation.append(f"Computed triangle {a}{b}{c} area = {area:.6f}.")

        return {
            "status": "solved",
            "solver": self.name,
            "solver_version": self.version,
            "method": method,
            "solutions": [computed_outputs],
            "solved_coords": {str(k): v for k, v in solved_coords.items()},
            "derivation": derivation or ["Resolved geometric entities and metric quantities."],
        }
