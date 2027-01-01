"""Deterministic compliance check. No model decides a number here."""
from __future__ import annotations

from dataclasses import dataclass, field

from .ontology import Ontology, Requirement

PASS, CONDITIONAL, FAIL, UNKNOWN = "적합", "조건부 적합", "부적합", "판단 불가"
# unit -> (dimension, factor to the base unit)
UNITS = {"mm": ("L", 1e-3), "cm": ("L", 1e-2), "m": ("L", 1.0), "km": ("L", 1e3),
         "미터": ("L", 1.0), "센티미터": ("L", 1e-2), "밀리미터": ("L", 1e-3), "㎜": ("L", 1e-3), "㎝": ("L", 1e-2),
         "%": ("R", 1.0), "퍼센트": ("R", 1.0), "km/h": ("V", 1.0), "㎞/h": ("V", 1.0),
         "MPa": ("P", 1.0), "kPa": ("P", 1e-3), "N/mm²": ("P", 1.0), "℃": ("T", 1.0), "°C": ("T", 1.0), "도": ("A", 1.0), "m/%": ("K", 1.0),
         "㎛": ("L", 1e-6), "μm": ("L", 1e-6), "um": ("L", 1e-6),
         "lx": ("E", 1.0), "lux": ("E", 1.0), "럭스": ("E", 1.0), "룩스": ("E", 1.0),
         "N": ("F", 1.0), "kN": ("F", 1e3), "배": ("X", 1.0),
         "일": ("D", 1.0), "시간": ("D", 1 / 24), "분": ("D", 1 / 1440), "주": ("D", 7.0), "개월": ("D", 30.0), "년": ("D", 365.0)}
# Words that also start ordinary Korean words ("주간선도로") are compared but never read after a number.
LOOSE = {"N", "배", "일", "시간", "분", "주", "개월", "년"}
EPS = 1e-9


def convert(value: float, src: str, dst: str) -> float:
    if not src or src == dst:
        return value
    a, b = UNITS.get(src), UNITS.get(dst)
    if not a or not b or a[0] != b[0]:
        raise ValueError(f"cannot convert {src} to {dst}")
    return value * a[1] / b[1]


def satisfies(value: float, op: str, limit) -> bool:
    if op == "between":
        return limit[0] - EPS <= value <= limit[1] + EPS
    return {">=": value >= limit - EPS, "<=": value <= limit + EPS,
            ">": value > limit + EPS, "<": value < limit - EPS}[op]


def matches(want, got) -> bool:
    if isinstance(want, dict):
        return want.get("min", float("-inf")) <= got < want.get("max", float("inf"))
    if isinstance(want, (list, tuple)):
        return got in want
    return want == got


@dataclass
class Verdict:
    property: str
    value: float
    unit: str
    verdict: str
    reason: str
    requirement: Requirement | None = None
    limit: float | tuple | None = None
    missing: list[str] = field(default_factory=list)
    clause: str = ""


class RuleChecker:
    def __init__(self, onto: Ontology):
        self.onto = onto

    def _facts(self, prop: str, facts: dict) -> dict:
        # Defaults fill in; the property being judged is never its own selection condition.
        merged = {**{k: c["default"] for k, c in self.onto.conditions.items() if "default" in c},
                  **{k: f for k, f in facts.items() if f is not None}}
        return {k: f for k, f in merged.items() if k != prop}

    def candidates(self, prop: str, facts: dict) -> list[Requirement]:
        """Requirements on `prop` that the known facts do not rule out."""
        facts = self._facts(prop, facts)
        cand = [r for r in self.onto.requirements if r.property == prop
                and all((k not in facts and not r.explicit) or (k in facts and matches(w, facts[k]))
                        for k, w in r.when.items())]
        return [r for r in cand if r.explicit] or cand

    def check(self, prop: str, value: float, unit: str, facts: dict) -> Verdict:
        o, label = self.onto, self.onto.label(prop)
        want_unit = o.properties[prop]["unit"]
        try:
            v = convert(value, unit, want_unit)
        except ValueError as e:
            return Verdict(prop, value, unit, UNKNOWN, f"단위를 비교할 수 없습니다 ({e})")
        cand, facts = self.candidates(prop, facts), self._facts(prop, facts)
        clause = next((r.clause for r in o.requirements if r.property == prop), "")
        if not cand:
            return Verdict(prop, v, want_unit, UNKNOWN,
                           f"주어진 조건에 해당하는 {label} 기준이 표에 없습니다", clause=clause)
        missing = list(dict.fromkeys(k for r in cand for k in [*r.when, *([r.divide_by] if r.divide_by else [])]
                                     if k not in facts))
        outcomes = [self._judge(r, v, facts) for r in cand]
        kinds = {x[0] for x in outcomes}
        if len(kinds) == 1 and kinds != {UNKNOWN}:
            # Every candidate agrees; report the one closest to the value.
            i = min(range(len(cand)), key=lambda n: self._gap(v, outcomes[n][1]))
            r, (kind, lim) = cand[i], outcomes[i]
            text = f"{label} {v:g}{want_unit}, 기준 {o.limit_text(r, lim)}"
            cond = o.describe(r.when)
            if cond and not missing:
                text += f" ({cond})"
            if missing:
                text += " — " + ", ".join(map(o.label, missing)) + "이(가) 무엇이든 결과가 같습니다"
            if kind == CONDITIONAL:
                text += f". 단서: {r.relief['when']}"
            if r.note:
                text += f". 참고: {r.note}"
            return Verdict(prop, v, want_unit, kind, text, r, lim, [], r.clause)
        lims = sorted({o.limit_text(r, l) for r, (_, l) in zip(cand, outcomes) if l is not None})
        if not missing:
            return Verdict(prop, v, want_unit, UNKNOWN, f"여러 {label} 기준이 함께 해당합니다: {' / '.join(lims)}",
                           clause=clause)
        shown = " / ".join(lims[:4]) + (" 등" if len(lims) > 4 else "")
        return Verdict(prop, v, want_unit, UNKNOWN,
                       f"{', '.join(map(o.label, missing))} 정보가 필요합니다. 조건에 따라 기준이 달라집니다: {shown}",
                       missing=missing, clause=clause)

    @staticmethod
    def _gap(v, lim) -> float:
        return min(abs(v - x) for x in (lim if isinstance(lim, tuple) else (lim,)))

    @staticmethod
    def _judge(r: Requirement, v: float, facts: dict):
        lim = r.limit
        if r.divide_by:
            by = facts.get(r.divide_by)
            if not by:
                return UNKNOWN, None
            lim = lim / by
        if satisfies(v, r.op, lim):
            return PASS, lim
        if r.relief:
            loose = r.relief["limit"] if "limit" in r.relief else lim + r.relief["add"]
            if satisfies(v, r.op, loose):
                return CONDITIONAL, lim
        return FAIL, lim
