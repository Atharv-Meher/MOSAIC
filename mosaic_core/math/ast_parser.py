"""Safe restricted AST parser for mathematical expressions (never uses eval/exec)."""

from __future__ import annotations

import ast
import math
import re
from typing import Any

import sympy as sp

from mosaic_core.domain.errors import SecurityViolationError, ValidationError

MAX_AST_DEPTH = 25
MAX_AST_NODES = 150
MAX_EXPONENT = 20
MAX_EXPR_LENGTH = 500

ALLOWED_FUNCTIONS: dict[str, Any] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
}

ALLOWED_CONSTANTS: dict[str, Any] = {
    "pi": sp.pi,
    "E": sp.E,
    "e": sp.E,
}


def normalize_math_text(expr: str) -> str:
    """Normalize LaTeX/caret notation into restricted arithmetic syntax."""
    s = expr.strip()
    s = s.replace("^", "**")
    s = s.replace("\\cdot", "*").replace("\\times", "*")
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = s.replace("\\pi", "pi").replace("\\sin", "sin").replace("\\cos", "cos").replace("\\tan", "tan")
    s = s.replace("{", "(").replace("}", ")")
    # Insert implicit multiplication like 2x -> 2*x, 2(x+1) -> 2*(x+1)
    s = re.sub(r"(\d)([A-Za-z(])", r"\1*\2", s)
    s = re.sub(r"(\))([A-Za-z0-9(])", r"\1*\2", s)
    return s


def _check_ast_safety(node: ast.AST, depth: int = 0) -> int:
    if depth > MAX_AST_DEPTH:
        raise SecurityViolationError(f"Expression AST depth exceeds maximum ({MAX_AST_DEPTH})")

    count = 1
    if isinstance(node, ast.Expression):
        count += _check_ast_safety(node.body, depth + 1)
    elif isinstance(node, ast.BinOp):
        if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            raise ValidationError(f"Unsupported binary operator: {type(node.op).__name__}")
        if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant):
            if isinstance(node.right.value, (int, float)) and abs(node.right.value) > MAX_EXPONENT:
                raise SecurityViolationError(f"Exponent {node.right.value} exceeds maximum ({MAX_EXPONENT})")
        if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.UnaryOp) and isinstance(node.right.operand, ast.Constant):
            val = node.right.operand.value
            if isinstance(val, (int, float)) and abs(val) > MAX_EXPONENT:
                raise SecurityViolationError(f"Exponent exceeds maximum ({MAX_EXPONENT})")
        count += _check_ast_safety(node.left, depth + 1)
        count += _check_ast_safety(node.right, depth + 1)
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.UAdd, ast.USub)):
            raise ValidationError(f"Unsupported unary operator: {type(node.op).__name__}")
        count += _check_ast_safety(node.operand, depth + 1)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
            func_name = node.func.id if isinstance(node.func, ast.Name) else type(node.func).__name__
            raise ValidationError(f"Unsupported or disallowed function call: '{func_name}'")
        if node.keywords:
            raise ValidationError("Keyword arguments are not permitted in mathematical expressions")
        if len(node.args) != 1:
            raise ValidationError(f"Function '{node.func.id}' expects exactly 1 argument")
        for arg in node.args:
            count += _check_ast_safety(arg, depth + 1)
    elif isinstance(node, ast.Name):
        if node.id.startswith("__"):
            raise SecurityViolationError("Dunder identifiers are forbidden")
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
            raise ValidationError("Only numeric constants are permitted")
        if isinstance(node.value, float) and (math.isnan(node.value) or math.isinf(node.value)):
            raise ValidationError("NaN/Inf constants are not permitted")
    else:
        raise SecurityViolationError(f"Disallowed syntax node: {type(node).__name__}")

    if count > MAX_AST_NODES:
        raise SecurityViolationError(f"Expression node count exceeds maximum ({MAX_AST_NODES})")
    return count


def _ast_to_sympy(node: ast.AST, symbols_out: dict[str, sp.Symbol]) -> sp.Expr:
    if isinstance(node, ast.Expression):
        return _ast_to_sympy(node.body, symbols_out)
    if isinstance(node, ast.Constant):
        val = node.value
        if isinstance(val, int):
            return sp.Integer(val)
        return sp.Float(val) if "." in str(val) else sp.Rational(str(val))
    if isinstance(node, ast.Name):
        if node.id in ALLOWED_CONSTANTS:
            return ALLOWED_CONSTANTS[node.id]
        if node.id not in symbols_out:
            symbols_out[node.id] = sp.Symbol(node.id, real=True)
        return symbols_out[node.id]
    if isinstance(node, ast.UnaryOp):
        operand = _ast_to_sympy(node.operand, symbols_out)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        left = _ast_to_sympy(node.left, symbols_out)
        right = _ast_to_sympy(node.right, symbols_out)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left**right
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn = ALLOWED_FUNCTIONS[node.func.id]
        arg = _ast_to_sympy(node.args[0], symbols_out)
        return fn(arg)
    raise ValidationError("Unable to convert AST node to SymPy expression")


def parse_safe_expression(expr: str) -> tuple[sp.Expr, dict[str, sp.Symbol]]:
    """Safely parse a mathematical expression string into a SymPy Expr and symbol map."""
    if len(expr) > MAX_EXPR_LENGTH:
        raise SecurityViolationError(f"Expression length exceeds {MAX_EXPR_LENGTH} characters")

    normalized = normalize_math_text(expr)
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValidationError(f"Invalid mathematical expression '{expr}': {exc}") from exc

    _check_ast_safety(tree)
    symbols_out: dict[str, sp.Symbol] = {}
    sp_expr = _ast_to_sympy(tree, symbols_out)
    return sp_expr, symbols_out


def parse_safe_equation(equation: str) -> tuple[sp.Expr, dict[str, sp.Symbol]]:
    """Parse 'lhs = rhs' into lhs - rhs == 0 SymPy expression."""
    if "=" not in equation:
        return parse_safe_expression(equation)
    parts = equation.split("=")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValidationError(f"Malformed equation '{equation}'")
    lhs, syms_l = parse_safe_expression(parts[0])
    rhs, syms_r = parse_safe_expression(parts[1])
    merged = {**syms_l, **syms_r}
    return lhs - rhs, merged
