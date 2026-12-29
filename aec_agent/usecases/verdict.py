"""Compliance items for standards text: a keyed limit paired with a passing or failing value."""
import re

from ..config import read_jsonl
from . import BUILDERS, ItemBuilder, key_path
from .rule_table import ASK


def measured(limit: float, qualifier: str, want_pass: bool) -> float | None:
    """A value clearly on one side of the limit."""
    if not limit or qualifier not in ("이상", "초과", "이하", "이내", "미만"):
        return None
    return round(limit * (1.2 if (qualifier in ("이상", "초과")) == want_pass else 0.8), 3)


NEGATED = {"이상": "미만", "초과": "이하", "이하": "초과", "미만": "이상", "이내": "초과"}


def effective(context: str, limit: float, unit: str, qualifier: str) -> str:
    """'5 mm 이상 발생하여서는 안 된다' limits from above, not below."""
    m = re.search(rf"(?<![\d.]){re.escape(f'{limit:g}')}(?:\.0+)?\s*{re.escape(unit)}\s*{qualifier}([^.\n]{{0,30}})", context)
    denied = m and re.search(r"(?:서는|면|해선|지)\s*(?:안|아니)|않(?:아야|도록)|없(?:어야|도록)|금지", m[1])
    return NEGATED.get(qualifier, qualifier) if denied else qualifier


@BUILDERS.register("verdict_from_limits")
class VerdictItems(ItemBuilder):
    def build(self):
        out = []
        for n, it in enumerate(read_jsonl(key_path(self.cfg, self.p["source"]))):
            m, unit, ok = it["meta"], it["gold"]["unit"], n % 2 == 0
            qualifier = effective(m["context"], it["gold"]["value"], unit, m["qualifier"])
            value = measured(it["gold"]["value"], qualifier, ok)
            if value is None or (unit == "%" and value > 100):
                continue
            cond = f" ({m['condition']})" if m["condition"] else ""
            out.append(self.item(f"「{it['doc']}」 기준으로 {m['item']}{cond} 값이 {value:g}{unit}이다. {ASK}",
                                 {"verdict": "적합" if ok else "부적합"}, it["evidence"], it["doc"], it["code"],
                                 item=m["item"], condition=m["condition"], value=value, unit=unit,
                                 limit=f"{it['gold']['value']:g}{unit} {qualifier}"))
        return out[:self.p.get("max_items")]
