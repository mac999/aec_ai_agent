"""Domain ontology: vocabulary, and rule tables flattened into requirements."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import load_data

OP_TEXT = {">=": "이상", "<=": "이하", "between": "범위"}


def _number(key):
    return int(key) if isinstance(key, str) and key.isdigit() else key


@dataclass(frozen=True)
class Requirement:
    """One cell of a rule table: under `when`, `property` must satisfy op limit."""
    id: str
    property: str
    clause: str
    op: str
    limit: float | tuple
    unit: str
    when: dict = field(default_factory=dict)
    relief: dict | None = None
    note: str = ""
    table: int | None = None
    divide_by: str | None = None
    explicit: bool = False          # applies only when its conditions are stated, and then alone

    def as_dict(self) -> dict:
        return asdict(self)


class Ontology:
    def __init__(self, path: str | Path):
        d = load_data(path)
        self.norm, self.conditions = d["norm"], d["conditions"]
        self.properties, self.rules = d["properties"], d["rules"]
        self.text_tables = {int(k): v for k, v in d.get("text_tables", {}).items()}
        self.formulas = d.get("formulas", [])
        self.requirements = [r for rule in self.rules for r in self._flatten(rule)]

    def label(self, key: str) -> str:
        return (self.properties.get(key) or self.conditions.get(key) or {"label": key})["label"]

    def _flatten(self, rule: dict):
        prop = rule.get("property", rule["id"])
        cols = rule.get("cols") or [{}]
        # A key any column mentions splits the table, so its default applies elsewhere.
        named = {k for c in cols for k in c}
        base = dict(rule.get("require", {}))
        base.update({k: v["default"] for k, v in self.conditions.items()
                     if "default" in v and k in named})
        rows = rule.get("rows") or {None: rule.get("values", [rule.get("value")])}
        rows = {_number(k): v for k, v in rows.items()}      # JSON keys are strings
        keys = list(rows)
        for i, key in enumerate(keys):
            vals = rows[key] if isinstance(rows[key], list) else [rows[key]]
            for j, (col, val) in enumerate(zip(cols, vals, strict=True)):
                if val is None:
                    continue
                when = {**base, **col}
                if key is not None:
                    when[rule["row"]] = key
                    if rule.get("row_match") == "floor":
                        when[rule["row"]] = {"min": key, **({"max": keys[i - 1]} if i else {})}
                div = rule.get("divide")
                yield Requirement(
                    f"{rule['id']}:{key if key is not None else '-'}:{j}", prop, rule["clause"], rule["op"],
                    tuple(val) if isinstance(val, list) else val, self.properties[prop]["unit"], when,
                    rule.get("relief"), rule.get("note", ""), rule.get("table"),
                    div["by"] if div and div["col"] == j else None, bool(rule.get("explicit")))

    def describe(self, when: dict) -> str:
        """Conditions as Korean text; unstated defaults are left out."""
        out = []
        for k, v in when.items():
            c = self.conditions[k]
            if v == c.get("default"):
                continue
            unit = c.get("unit", "")
            v = f"{v:g}" if isinstance(v, float) else v
            if isinstance(v, dict):
                txt = " ".join(f"{v[b]}{unit} {w}" for b, w in (("min", "이상"), ("max", "미만")) if v.get(b))
            elif isinstance(v, bool):
                txt = "해당" if v else "해당 없음"
            else:
                txt = "·".join(map(str, v)) if isinstance(v, (list, tuple)) else f"{v}{unit}"
            out.append(f"{c['label']} {txt}")
        return ", ".join(out)

    def limit_text(self, r: Requirement, limit=None) -> str:
        lim = r.limit if limit is None else limit
        if r.op == "between":
            return f"{lim[0]:g}{r.unit} 이상 {lim[1]:g}{r.unit} 이하"
        return f"{lim:g}{r.unit} {OP_TEXT[r.op]}"

    def table_rows(self, number: int) -> list[list[str]]:
        """A table as text rows, for the document the generator reads."""
        if number in self.text_tables:
            return [[str(c) for c in r] for r in self.text_tables[number]]
        out = [["적용 조건", "기준"]]
        for r in self.requirements:
            if r.table == number:
                lim = f"{r.limit:g}/θ {r.unit} 이상" if r.divide_by else self.limit_text(r)
                out.append([self.describe(r.when) or "공통", f"{self.label(r.property)} {lim}"])
        return out if len(out) > 1 else []
