"""Items whose answers follow from the statute's own tables."""
import random

from ..checker import RuleChecker, convert
from ..ontology import Ontology, Requirement
from . import BUILDERS, ItemBuilder

ASK = "적합, 조건부 적합, 부적합, 판단 불가 중 하나로 답하고 근거를 설명해 줘."


@BUILDERS.register("rule_table")
class RuleTableItems(ItemBuilder):
    """mode 'verdict': a design value to judge; mode 'lookup': the limit itself."""

    def build(self):
        rng = random.Random(self.cfg.at("benchmark.seed"))
        self.onto = Ontology(self.cfg["ontology"])
        self.checker = RuleChecker(self.onto)
        pool: dict[str, list[Requirement]] = {}
        for r in self.onto.requirements:
            if not r.divide_by and r.when.get("small_car_road") is not True:
                pool.setdefault(r.property, []).append(r)
        make = self._verdict if self.p["mode"] == "verdict" else self._lookup
        out = []
        for prop, reqs in pool.items():
            for i, r in enumerate(rng.sample(reqs, min(self.p["per_property"], len(reqs)))):
                it = make(prop, r, rng, i)
                if it:
                    out.append(it)
        return out

    def _facts(self, r, rng) -> dict:
        facts = {}
        for k, v in r.when.items():
            if isinstance(v, dict):
                lo, hi = v.get("min", 20), v.get("max", 120)
                steps = [x for x in range(20, 130, 10) if lo <= x < hi or (x == lo == 120)]
                if k == "intersection_angle":
                    steps = [10]
                facts[k] = rng.choice(steps or [lo])
            else:
                facts[k] = rng.choice(v) if isinstance(v, list) else v
        return facts

    def _say(self, facts) -> str:
        return self.onto.describe(facts)

    def _verdict(self, prop, r, rng, i):
        facts = self._facts(r, rng)
        lim = r.limit if isinstance(r.limit, (int, float)) else r.limit[0]
        step = {"m": 0.05 if lim < 10 else max(5, round(lim * 0.1)), "%": 0.5, "km/h": 10, "cm": 5, "m/%": 1}[r.unit]
        better = 1 if r.op in (">=", "between") else -1
        # Cycle: meets, exactly meets, misses. With a proviso: inside it, then beyond it.
        values = [lim + better * step, lim - better * step, lim, lim - better * step * 2]
        if r.relief:
            loose = r.relief["limit"] if "limit" in r.relief else lim + r.relief["add"]
            if loose != lim:
                values = [(lim + loose) / 2, lim, loose - better * step, lim + better * step, loose]
        value = values[i % len(values)]
        if value <= 0:
            value = lim
        hidden = None
        if i % 5 == 4 and len(facts) > 1:            # leave one needed fact out
            hidden = rng.choice([k for k in facts if k != "small_car_road"])
            facts = {k: v for k, v in facts.items() if k != hidden}
        value = round(value, 3)
        v = self.checker.check(prop, value, r.unit, facts)
        label = self.onto.label(prop)
        said = self._say(facts)
        q = f"{said + ' 조건에서 ' if said else ''}{label} {value:g}{r.unit}로 설계했다. 기준에 맞는지 {ASK}"
        return self.item(q, {"verdict": v.verdict, "missing": [self.onto.label(m) for m in v.missing]},
                         [f"{r.clause}("], self.onto.norm["title"], "", property=prop, clause=r.clause, hidden=hidden)

    def _lookup(self, prop, r, rng, i):
        facts = self._facts(r, rng)
        cand = self.checker.candidates(prop, facts)
        if len({c.limit for c in cand}) != 1 or isinstance(r.limit, (tuple, list)):
            return None
        said, label = self._say(facts), self.onto.label(prop)
        kind = "최소" if r.op == ">=" else "최대"
        q = f"{said + ' 조건에서 ' if said else ''}{label}의 {kind} 기준은 얼마인가?"
        return self.item(q, {"value": convert(cand[0].limit, r.unit, r.unit), "unit": r.unit},
                         [f"{r.clause}("], self.onto.norm["title"], "", property=prop, clause=r.clause)
