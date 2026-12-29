"""Grading: what counts as right for an answer, and for the evidence it used."""
from __future__ import annotations

import re

from ..checker import CONDITIONAL, FAIL, PASS, UNKNOWN, convert
from ..glyphs import clean

VALUE = re.compile(r"(?P<speed>시속\s*)?(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<unit>km/h|㎞/h|m/s|N/㎟|N/mm2|N/mm²|MPa|kPa|kN|mm|㎜|cm|㎝|km|m²|㎡|m/%|m|%|퍼센트|센티미터|밀리미터|미터|℃|°C|킬로미터|일|시간|분|회|배|년|도)?")
LABELS = re.compile(rf"{CONDITIONAL}|{FAIL}|{UNKNOWN}|판단불가|판단할 수 없|확인할 수 없|{PASS}(?!\s?(?:여부|판정|성))")


def grade_numeric(answer: str, gold: dict) -> bool:
    """The keyed figure, in its unit or an equivalent one, is the first or a bolded claim."""
    for m in VALUE.finditer(answer):
        v, unit = float(m["n"].replace(",", "")), "km/h" if m["speed"] else m["unit"] or ""
        if not gold["unit"] or not unit:
            if abs(v - gold["value"]) < 1e-9 and unit == gold["unit"]:
                return True
            continue
        try:
            v = convert(v, unit, gold["unit"])
        except ValueError:
            continue
        if abs(v - gold["value"]) <= 1e-6 * max(1, abs(gold["value"])):
            return True
    return False


def read_verdict(answer: str) -> str:
    m = LABELS.search(answer)
    if not m:
        return ""
    return UNKNOWN if m[0] in (UNKNOWN, "판단불가", "판단할 수 없", "확인할 수 없") else m[0]


def grade_verdict(answer: str, gold: dict) -> bool:
    return read_verdict(answer) == gold["verdict"]


GRADERS = {"numeric": grade_numeric, "verdict": grade_verdict}


def evidence_rank(sources: list[dict], item: dict) -> int | None:
    """1-based position of the first source holding the keyed clause or span."""
    clause = item["meta"].get("clause")
    want = [re.sub(r"\s+", "", clean(s)) for s in item["evidence"]]
    for i, s in enumerate(sources, 1):
        if clause:
            hit = s["title"] == item["doc"] and s["clause"] == clause
        else:
            flat = re.sub(r"\s+", "", s["text"])
            hit = any(w in flat for w in want)
        if hit:
            return i
    return None
