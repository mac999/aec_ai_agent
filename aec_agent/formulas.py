"""Quantities worked out in code from a formula the standards state. No model does arithmetic."""
from __future__ import annotations

import ast
import math
import operator

from .checker import CONDITIONAL, PASS

CALC = "계산"
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
FUNCS = {"sqrt": math.sqrt, "abs": abs}


def evaluate(expr: str, env: dict[str, float]) -> float:
    """+ - * / ** sqrt abs over numbers and the given variables; anything else is refused."""
    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in env:
            return float(env[n.id])
        if isinstance(n, ast.BinOp) and type(n.op) in BINARY:
            return BINARY[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and len(n.args) == 1:
            return FUNCS[n.func.id](walk(n.args[0]))
        raise ValueError(f"not allowed in a formula: {ast.dump(n)[:60]}")
    return walk(ast.parse(expr, mode="eval"))


def shown(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".") if abs(x) < 1e4 else f"{x:,.0f}"


class Formulas:
    def __init__(self, onto):
        self.onto, self.all = onto, onto.formulas

    def relevant(self, props) -> list[dict]:
        props = set(props)
        return [f for f in self.all if props & set(f["vars"].values())]

    def inputs(self) -> set[str]:
        return {p for f in self.all for p in f["vars"].values()}

    def work(self, known: dict[str, float], asked) -> list[dict]:
        """Rows for the answer: each unknown that can be solved, then any recommended band."""
        out, asked = [], set(asked)
        for f in self.all:
            letters = {k: p for k, p in f["vars"].items()}
            env = {k: known[p] for k, p in letters.items() if p in known}
            missing = [k for k in letters if k not in env]
            unit = lambda k: self.onto.properties[letters[k]]["unit"]
            if len(missing) == 1 and letters[missing[0]] in asked:
                k = missing[0]
                try:
                    env[k] = evaluate(f["solve"][k], env)
                except (ValueError, ZeroDivisionError, KeyError):
                    continue
                given = " · ".join(f"{x} = {shown(env[x])}{unit(x)}" for x in letters if x != k)
                out.append({"item": self.onto.label(letters[k]), "value": f"{shown(env[k])}{unit(k)}", "verdict": CALC,
                            "reason": f"{k} = {f['solve'][k].replace('sqrt', '√').replace('**', '^').replace('*', '·')} = {shown(env[k])}{unit(k)} ({given}; {f['label']})",
                            "method": "계산식", "formula": f["id"], "source": f["source"], "missing": []})
            r = f.get("range")
            if r and r["of"] in env:
                try:
                    low, high = evaluate(r["low"], env), evaluate(r["high"], env)
                except (ValueError, ZeroDivisionError):
                    continue
                v, inside = env[r["of"]], low <= env[r["of"]] <= high
                out.append({"item": self.onto.label(letters[r["of"]]), "value": f"{shown(v)}{unit(r['of'])}",
                            "verdict": PASS if inside else CONDITIONAL, "method": "계산식", "formula": f["id"], "source": r["source"],
                            "reason": f"{r['kind']} 범위 {r['text']} ({shown(low)}~{shown(high)}{unit(r['of'])})"
                            + ("" if inside else "를 벗어납니다. 지형·교각 등 사유를 검토하십시오"), "missing": []})
        return out
