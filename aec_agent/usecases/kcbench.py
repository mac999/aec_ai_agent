"""Items mined by kcbench, from this project's documents or from its published key."""
import json
import re

from ..adapters.tools import KcbenchTool
from ..clauses import CODE_REF
from ..config import read_jsonl
from . import BUILDERS, ItemBuilder
from .screen import screen


def span(context: str, start: int) -> str:
    """Up to forty characters around the keyed figure on its own line, whitespace removed.

    Kept to one line so it never runs across a clause heading, where the two
    chunkings differ. A line too short to identify the passage is widened.
    """
    a, b = context.rfind("\n", 0, start) + 1, context.find("\n", start)
    b = len(context) if b < 0 else b
    if len(re.sub(r"\s+", "", context[a:b])) < 12:
        a, b = max(0, start - 30), start + 14
    before, after = (re.sub(r"\s+", "", s) for s in (context[a:start], context[start:b]))
    return before[-28:] + after[:12]


@BUILDERS.register("kcbench")
class KcbenchItems(ItemBuilder):
    """origin 'mined' runs kcbench here; origin 'published' reads its v0.5.4 key."""

    def _source(self):
        if self.p["origin"] == "published":
            return self.cfg.path("kcbench") / self.p["key_dir"] / self.p["file"]
        tool = KcbenchTool(self.cfg)
        for cmd, *args in (("holdout",), ("tracks", "--tracks", "2"), ("usecases",)):
            tool(cmd, *args)
        return tool.out / "kcbench" / self.p["file"]

    def build(self):
        docs = json.loads((self.cfg.path("output") / "corpus" / "documents.json").read_text(encoding="utf-8"))
        replaced, rows = {d["title"] for d in docs if not d["current"]}, []
        for r in read_jsonl(self._source()):
            if r["doc"] in replaced:                # its answer may no longer be the rule
                continue
            prov = r.get("provenance") or {}
            if r.get("answer_value") is not None and prov.get("char_start") is not None:
                rows.append({"context": r["context"], "start": prov["char_start"], "end": prov["char_end"], "doc": r["doc"],
                             "value": r["answer_value"], "unit": r.get("answer_unit", ""), "qualifier": r.get("qualifier", ""),
                             "kcbench_id": r["id"]})
        out = []
        for r in screen(self.cfg, rows):
            m = CODE_REF.search(r["doc"].replace("_", " "))
            cond = f" ({r['condition']})" if r["condition"] else ""
            out.append(self.item(f"「{r['doc']}」에서 정한 {r['item']}{cond}의 기준값은 얼마인가?",
                                 {"value": r["value"], "unit": r["unit"]}, [span(r["context"], r["start"])], r["doc"],
                                 f"{m[1]} {m[2]} {m[3]} {m[4]}" if m else "",
                                 **{k: r[k] for k in ("kcbench_id", "context", "item", "condition", "qualifier")}))
        return out[:self.p.get("max_items")]
