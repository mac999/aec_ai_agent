"""Question -> facts, values to check, properties asked about.

Rules read what they can. The model only fills gaps, and any number it
returns that is not in the question is discarded.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..checker import LOOSE, UNITS, convert
from ..ontology import Ontology

NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
UNIT = "|".join(sorted(map(re.escape, UNITS.keys() - LOOSE), key=len, reverse=True))
# A value outside the ontology: "<item> 값이 1.44배이다", "<item>가 32MPa 나왔는데".
ANY_UNIT = "|".join(sorted(map(re.escape, [*UNITS, "명", "개", "회", "개소", "본"]), key=len, reverse=True))
VALUE = re.compile(rf"{NUM}\s*({ANY_UNIT})(?=$|[\s,.?!)~]|이[다고면며야]|인|입니|면|라면|이라|로|으로|이|가|은|는|을|를|나|까지|정도|에|의|씩|짜리)")
CHECKING = re.compile(r"적합|부적합|맞[아나는니냐]|만족|괜찮|돼[?요]?|되[나는니]|될까|가능|합격|문제|충족|써도|해도|이다[.?]?\s*$|기준에")
TAIL = re.compile(r"(?:\s|값|이|가|은|는|을|를|의|:|=|로|으로)+$")

@dataclass
class Parsed:
    facts: dict = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)      # {property, value, unit}
    asks: list[str] = field(default_factory=list)         # properties asked without a value
    other: list[dict] = field(default_factory=list)       # values outside the ontology {item, value, unit}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def fits(unit, want) -> bool:
    """A value whose unit cannot become the property's unit is not that property."""
    try:
        convert(1.0, str(unit or ""), str(want or ""))
        return True
    except ValueError:
        return not unit or str(unit) not in UNITS


class QuestionParser:
    def __init__(self, onto: Ontology, profile: dict):
        words = profile.get("vocabulary", {})
        self.onto, self.subject = onto, profile["prompts"]["subject"]
        self.synonyms = {k: v for k, v in words.get("synonyms", {}).items() if k in onto.conditions}
        self.flags = {k: v for k, v in words.get("flags", {}).items() if k in onto.conditions}
        table = [(a, "p", k) for k, p in onto.properties.items() for a in p["aliases"]]
        table += [(a, "c", k) for k, c in onto.conditions.items() for a in c.get("aliases", [])]
        # Longest alias first, so "교차로 종단경사" is not read as "종단경사".
        self.aliases = sorted(table, key=lambda x: -len(x[0]))

    def rules(self, q: str, expecting: tuple | list = ()) -> Parsed:
        """`expecting` names facts the last turn asked for; they are read as facts here."""
        out, taken = Parsed(), [False] * len(q)
        found: list[tuple[int, str, str, float | None, str]] = []
        for alias, kind, key in self.aliases:
            pat = r"\s*".join(map(re.escape, alias.split()))
            for m in re.finditer(pat, q):
                if any(taken[m.start():m.end()]):
                    continue
                taken[m.start():m.end()] = [True] * (m.end() - m.start())
                v = re.match(rf"\s*(?:\([^)]*\))?\s*(?:[A-Za-z]{{1,2}}\s*(?=[=:]|\d))?\s*(?:은|는|이|가|을|를|의|:|=|값)?\s*(?:시속\s*)?{NUM}\s*({UNIT})?", q[m.end():])
                # "80km/h 설계속도" reads backwards only for the speed itself.
                back = None if v else (re.search(rf"{NUM}\s*(km/h)\s*(?:의\s*)?$", q[:m.start()]) if key == "design_speed" else None)
                g = v or back
                found.append((m.start(), kind, key, _num(g[1]) if g else None, (g[2] or "") if g else ""))
        for name, words in self.synonyms.items():
            for w, val in words.items():
                if w in q:
                    out.facts[name] = val
                    break
        for name, f in self.flags.items():
            if re.search(f["if"], q):
                out.facts[name] = not (f.get("unless") and re.search(f["unless"], q))
        found.sort()
        props = {k for _, _, k, _, _ in found} - {"design_speed", "ramp_speed", "intersection_angle",
                                                  "max_superelevation", "superelevation"}
        for _, kind, key, val, unit in found:
            if key in ("superelevation", "max_superelevation"):
                key, kind = ("max_superelevation", "c") if props or "max_superelevation" in expecting else ("superelevation", "p")
            if key == "design_speed":
                # On its own beside a road or area it is the value under review; otherwise a condition.
                alone = not props and "superelevation" not in {f[2] for f in found}
                kind = "p" if alone and out.facts.keys() & {"road_class", "area", "terrain"} else "c"
            if kind == "c":
                if val is not None:
                    out.facts[key] = val
            elif val is None:
                out.asks.append(key)
            elif key not in {c["property"] for c in out.checks}:
                out.checks.append({"property": key, "value": val, "unit": unit})
        checked = {c["property"] for c in out.checks}
        out.asks = [a for a in dict.fromkeys(out.asks) if a not in checked]
        return out

    def prompt(self, q: str) -> list[dict]:
        o = self.onto
        props = "\n".join(f"- {k}: {p['label']} ({p['unit']})" for k, p in o.properties.items())
        conds = "\n".join(f"- {k}: {c['label']}" + (f" {c['values']}" if "values" in c else f" ({c['unit']})")
                          for k, c in o.conditions.items())
        return [{"role": "system", "content":
                 f"{self.subject} 질문에서 값을 뽑아 JSON 하나로만 답하라. 질문에 없는 값은 절대 만들지 말고 생략하라.\n"
                 f"[조건 키]\n{conds}\n[검토 항목 키]\n{props}\n"
                 '형식: {"facts": {조건키: 값}, "checks": [{"property": 검토항목키, "value": 숫자, "unit": "단위"}], '
                 '"asks": [값 없이 기준만 물은 검토항목키], "other": [{"item": "목록에 없는 검토 항목 이름", "value": 숫자, "unit": "단위"}]}\n'
                 "other에는 사용자가 적합 여부를 물은 실제 시공·설계 값만 넣는다. 기준값 자체를 묻는 질문이면 비워 둔다.\n"
                 "표를 옮긴 글처럼 항목 이름과 측정값(설계값, 시험값)이 떨어져 있으면 둘을 묶어 한 항목으로 넣는다. "
                 "적용 조건에 적힌 숫자는 측정값이 아니다."},
                {"role": "user", "content": q}]

    def merge(self, q: str, base: Parsed, got: dict) -> Parsed:
        """Add the model's findings where the rules found nothing."""
        o, nums = self.onto, {_num(n) for n in re.findall(NUM, q)}

        def ok(v):
            return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) in nums
        for k, v in (got.get("facts") or {}).items() if isinstance(got.get("facts"), dict) else []:
            c = o.conditions.get(k)
            if c and k not in base.facts and ((v in c["values"]) if "values" in c else ok(v)):
                # A stated flag must have a trace in the question.
                if not isinstance(v, bool) or ((h := self.flags.get(k, {}).get("hint")) and re.search(h, q)):
                    base.facts[k] = v
        used = {c["value"] for c in base.checks} | {v for v in base.facts.values() if isinstance(v, float)}
        for c in got.get("checks") or []:
            if isinstance(c, dict) and c.get("property") in o.properties and ok(c.get("value")) \
                    and fits(c.get("unit"), o.properties[c["property"]].get("unit")) and c["value"] not in used and c["property"] not in {x["property"] for x in base.checks} \
                    and c["property"] not in base.facts:
                base.checks.append({"property": c["property"], "value": float(c["value"]), "unit": str(c.get("unit") or "")})
                base.asks = [a for a in base.asks if a != c["property"]]
                used.add(float(c["value"]))
        for c in got.get("other") or []:
            if isinstance(c, dict) and ok(c.get("value")) and c["value"] not in used and c.get("item"):
                base.other.append({"item": str(c["item"])[:60], "value": float(c["value"]), "unit": str(c.get("unit") or "")})
        speed = [c for c in base.checks if c["property"] == "design_speed"]
        if speed and len(base.checks) > 1:        # beside another value it is that value's condition
            base.checks.remove(speed[0])
            base.facts.setdefault("design_speed", speed[0]["value"])
        own = q.split("\n[사진 판독]")[0]           # the photo reading is not the user's own wording
        if not base.checks and not base.other and CHECKING.search(own):
            base.other = self.values(own, used)
        return base

    @staticmethod
    def values(q: str, used: set) -> list[dict]:
        """Values the model missed, one per phrase, named by the words before them. Brackets hold conditions."""
        flat = re.sub(r"\([^)]*\)|「[^」]*」|\[[^]]*\]", lambda m: " " * len(m[0]), q)
        out = []
        for part in re.split(r",(?!\d{3})|\.(?!\d)|[?!\n]|이고|인데|하고|기준으로", flat):
            found = [m for m in VALUE.finditer(part) if _num(m[1]) not in used]
            if not found:
                continue
            m = found[-1]                              # "28일 강도가 32MPa": the last one is measured
            head = TAIL.sub("", re.sub(r"[\d.,]+\s*[x×*]\s*$", "", part[:m.start()])).strip()
            words = head.split()[-6:]
            if words and len("".join(words)) >= 2:
                out.append({"item": " ".join(words)[:60], "value": _num(m[1]), "unit": m[2]})
                used = used | {_num(m[1])}
        return out[:4]
