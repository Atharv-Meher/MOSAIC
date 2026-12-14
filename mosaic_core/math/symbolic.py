"""Common Solver interface and symbolic algebra/calculus/linear-algebra engine."""

from __future__ import annotations

import re
from typing import Any, Protocol

import sympy as sp

from mosaic_core.math.ast_parser import parse_safe_equation, parse_safe_expression


class Solver(Protocol):
    name: str
    version: str

    def supports(self, problem_ir: dict[str, Any]) -> bool: ...

    def validate_input(self, problem_ir: dict[str, Any]) -> list[dict[str, str]]: ...

    def solve(self, problem_ir: dict[str, Any], budget: dict[str, Any] | None = None) -> dict[str, Any]: ...


class SymbolicSolver:
    name = "sympy_symbolic_solver"
    version = f"sympy-{sp.__version__}"

    SUPPORTED_DOMAINS = {"algebra", "calculus", "linear_algebra"}

    def supports(self, problem_ir: dict[str, Any]) -> bool:
        return problem_ir.get("domain") in self.SUPPORTED_DOMAINS

    def validate_input(self, problem_ir: dict[str, Any]) -> list[dict[str, str]]:
        issues: list[dict[str, str]] = []
        if not problem_ir.get("expressions") and not problem_ir.get("constraints"):
            issues.append({"code": "NO_EXPRESSIONS", "message": "Symbolic solver requires at least one expression or constraint."})
        return issues

    def solve(self, problem_ir: dict[str, Any], budget: dict[str, Any] | None = None) -> dict[str, Any]:
        domain = problem_ir.get("domain")
        expressions = problem_ir.get("expressions", [])
        unknowns = problem_ir.get("unknowns", [])
        instruction = str(problem_ir.get("_instruction", ""))

        if domain == "calculus":
            return self._solve_calculus(expressions, instruction, unknowns)

        equations: list[sp.Expr] = []
        all_syms: dict[str, sp.Symbol] = {}

        for exp in expressions:
            raw = exp.get("normalized") or exp.get("latex") or ""
            sp_eq, syms = parse_safe_equation(raw)
            equations.append(sp_eq)
            all_syms.update(syms)

        for c in problem_ir.get("constraints", []):
            if c.get("sense") == "eq":
                sp_eq, syms = parse_safe_equation(c["expression"])
                equations.append(sp_eq)
                all_syms.update(syms)

        if not equations:
            return {"status": "unsupported", "reason": "No equations available to solve."}

        # Determine target symbols
        target_syms: list[sp.Symbol] = []
        for u in unknowns:
            if u in all_syms:
                target_syms.append(all_syms[u])
        if not target_syms:
            target_syms = list(all_syms.values())

        if not target_syms:
            # Pure numeric simplification
            simplified = [str(sp.simplify(eq)) for eq in equations]
            return {
                "status": "solved",
                "solver": self.name,
                "solver_version": self.version,
                "method": "symbolic_simplification",
                "solutions": [{"simplified": simplified}],
                "equations": [str(eq) for eq in equations],
                "derivation": [f"Simplified {e} -> {s}" for e, s in zip(equations, simplified)],
            }

        raw_solutions = sp.solve(equations, target_syms, dict=True)
        if not raw_solutions:
            # Check if equations are contradictory
            return {
                "status": "no_solution",
                "solver": self.name,
                "solver_version": self.version,
                "method": "sympy_solve",
                "solutions": [],
                "equations": [str(eq) for eq in equations],
                "derivation": ["SymPy found no solution satisfying all equations simultaneously."],
            }

        formatted_solutions: list[dict[str, Any]] = []
        for sol in raw_solutions:
            entry: dict[str, Any] = {}
            for sym, val in sol.items():
                try:
                    num = float(sp.N(val))
                except Exception:
                    num = None
                entry[str(sym)] = {"exact": str(val), "numeric": num}
            formatted_solutions.append(entry)

        return {
            "status": "solved",
            "solver": self.name,
            "solver_version": self.version,
            "method": "sympy_solve",
            "target_symbols": [str(s) for s in target_syms],
            "solutions": formatted_solutions,
            "equations": [str(eq) for eq in equations],
            "derivation": [
                f"Solved {len(equations)} equation(s) for {[str(s) for s in target_syms]} using {self.version}."
            ],
        }

    def _solve_calculus(
        self,
        expressions: list[dict[str, Any]],
        instruction: str,
        unknowns: list[str],
    ) -> dict[str, Any]:
        lowered = instruction.lower()
        target_var = unknowns[0] if unknowns and len(unknowns[0]) <= 3 else "x"
        expr_text = ""
        if expressions:
            expr_text = expressions[0].get("normalized") or expressions[0].get("latex") or ""
            if "=" in expr_text:
                expr_text = expr_text.split("=")[-1].strip()
        else:
            m = re.search(r"(?:of|for)\s+([A-Za-z0-9_+\-*/^().\s]+)$", instruction, re.IGNORECASE)
            if m:
                expr_text = m.group(1).strip()

        if not expr_text:
            return {"status": "unsupported", "reason": "No calculus expression found."}

        sp_expr, syms = parse_safe_expression(expr_text)
        var_sym = syms.get(target_var) or (next(iter(syms.values())) if syms else sp.Symbol("x", real=True))

        if "integrat" in lowered or "integral" in lowered:
            antideriv = sp.integrate(sp_expr, var_sym)
            return {
                "status": "solved",
                "solver": self.name,
                "solver_version": self.version,
                "method": "sympy_integrate",
                "operation": "integrate",
                "expression": str(sp_expr),
                "variable": str(var_sym),
                "solutions": [{"integral": str(antideriv), "latex": sp.latex(antideriv)}],
                "derivation": [f"Computed indefinite integral of {sp_expr} w.r.t. {var_sym}: {antideriv} + C."],
            }

        deriv = sp.diff(sp_expr, var_sym)
        return {
            "status": "solved",
            "solver": self.name,
            "solver_version": self.version,
            "method": "sympy_diff",
            "operation": "differentiate",
            "expression": str(sp_expr),
            "variable": str(var_sym),
            "solutions": [{"derivative": str(deriv), "latex": sp.latex(deriv)}],
            "derivation": [f"Differentiated {sp_expr} w.r.t. {var_sym}: {deriv}."],
        }
