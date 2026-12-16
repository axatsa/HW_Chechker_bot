"""Safe, bounded mathematical plot rendering. No arbitrary Python evaluation."""
from __future__ import annotations

import io
import ast
import re
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations

_X = sp.Symbol("x")
_ALLOWED = {"x": _X, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "sqrt": sp.sqrt, "log": sp.log, "exp": sp.exp, "abs": sp.Abs, "pi": sp.pi, "E": sp.E}
_GLOBALS = {"__builtins__": {}, "Integer": sp.Integer, "Float": sp.Float, "Symbol": sp.Symbol, "Add": sp.Add, "Mul": sp.Mul, "Pow": sp.Pow, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "sqrt": sp.sqrt, "log": sp.log, "exp": sp.exp, "Abs": sp.Abs}
_TRANSFORMS = standard_transformations
_TOKEN = re.compile(r"^[0-9xX+\-*/().,^ \tA-Za-z_]+$")


def parse_math_expression(source: str) -> sp.Expr:
    source = source.strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    if len(source) > 180 or not _TOKEN.fullmatch(source):
        raise ValueError("Expression contains unsupported characters or is too long.")
    names = set(re.findall(r"[A-Za-z_]+", source))
    if not names.issubset(_ALLOWED):
        raise ValueError("Expression contains unsupported symbols.")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Expression syntax is invalid.") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 100:
        raise ValueError("Expression is too complex.")
    allowed_nodes = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult,
                     ast.Div, ast.Pow, ast.USub, ast.UAdd, ast.Constant, ast.Name, ast.Call,
                     ast.Load)
    if any(not isinstance(node, allowed_nodes) for node in nodes):
        raise ValueError("Expression contains unsupported syntax.")
    for node in nodes:
        if isinstance(node, ast.Name) and node.id not in _ALLOWED:
            raise ValueError("Expression contains unsupported symbols.")
        if isinstance(node, ast.Constant) and (not isinstance(node.value, (int, float)) or abs(node.value) > 1_000_000):
            raise ValueError("Numeric constants must be between -1,000,000 and 1,000,000.")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED or len(node.args) != 1 or node.keywords):
            raise ValueError("Only single argument math functions are allowed.")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            exponent = node.right
            if not isinstance(exponent, ast.Constant) or not isinstance(exponent.value, (int, float)) or abs(exponent.value) > 20:
                raise ValueError("Exponent must be a numeric constant between -20 and 20.")
    expression = parse_expr(source, local_dict=_ALLOWED, global_dict=_GLOBALS, transformations=_TRANSFORMS, evaluate=True)
    if expression.free_symbols - {_X}:
        raise ValueError("Only x is supported as a variable.")
    if sp.count_ops(expression) > 80:
        raise ValueError("Expression is too complex.")
    return expression


def render_plot(plot_spec: dict[str, Any]) -> io.BytesIO:
    curves = plot_spec.get("expressions") or []
    if not isinstance(curves, list) or not 1 <= len(curves) <= 4:
        raise ValueError("Expected one to four expressions.")
    x_min = float(plot_spec.get("x_min", -10))
    x_max = float(plot_spec.get("x_max", 10))
    if not np.isfinite([x_min, x_max]).all() or x_min >= x_max or x_max - x_min > 100:
        raise ValueError("Invalid plot range.")
    x_values = np.linspace(x_min, x_max, 700)
    fig, ax = plt.subplots(figsize=(8, 5), dpi=130)
    try:
        for i, curve in enumerate(curves):
            if not isinstance(curve, dict) or not isinstance(curve.get("expression"), str):
                raise ValueError("Invalid expression entry.")
            expr = parse_math_expression(curve["expression"])
            fn = sp.lambdify(_X, expr, modules=["numpy"])
            y_values = np.asarray(fn(x_values), dtype=float)
            if y_values.shape == ():
                y_values = np.full_like(x_values, y_values.item())
            y_values = np.where(np.isfinite(y_values) & (np.abs(y_values) < 1e5), y_values, np.nan)
            ax.plot(x_values, y_values, label=str(curve.get("label") or f"y{i + 1}"))
        ax.axhline(0, color="#444", linewidth=.8)
        ax.axvline(0, color="#444", linewidth=.8)
        ax.grid(True, alpha=.25)
        ax.set_xlim(x_min, x_max)
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.legend(loc="best")
        for point in plot_spec.get("key_points", [])[:12]:
            if isinstance(point, dict) and isinstance(point.get("x"), (int, float)) and isinstance(point.get("y"), (int, float)):
                ax.scatter([point["x"]], [point["y"]], s=24, zorder=3)
                ax.annotate(str(point.get("label") or f"({point['x']}, {point['y']})"), (point["x"], point["y"]), fontsize=8)
        output = io.BytesIO()
        fig.tight_layout()
        fig.savefig(output, format="png", bbox_inches="tight")
        output.seek(0)
        return output
    finally:
        plt.close(fig)
