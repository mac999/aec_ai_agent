"""Two-step items: the limit sits in a clause that the named clause only points to."""
import collections
import random

from ..config import read_jsonl
from . import BUILDERS, ItemBuilder


@BUILDERS.register("cross_reference")
class CrossReferenceItems(ItemBuilder):
    def build(self):
        d = self.cfg.path("output")
        nodes = {n["id"]: n for n in read_jsonl(d / "graph" / "nodes.jsonl")}
        chunks = {c["id"]: c for c in read_jsonl(d / "corpus" / "chunks.jsonl")}
        edges = read_jsonl(d / "graph" / "edges.jsonl")
        states = {}
        for e in edges:
            if e["rel"] == "STATES":
                states.setdefault(e["src"], []).append(nodes[e["dst"]])
        # A clause with several quantified references has no single right answer.
        targets = collections.Counter(e["src"] for e in edges if e["rel"] == "REFERS_TO" and e["dst"] in states)
        out = []
        for e in edges:
            a, b = nodes[e["src"]], nodes[e["dst"]]
            if e["rel"] != "REFERS_TO" or b["label"] != "Clause" or not (a.get("no") and b.get("title") and a["current"]):
                continue
            lims = [x for x in states.get(e["dst"], []) if len(x["sentence"]) > 25]
            if (targets[e["src"]] != 1 or len(states.get(e["dst"], [])) != 1 or not lims
                    or a["title"] == b["title"] or e["src"] in states):
                continue
            lim = lims[0]
            q = (f"「{a['doc_title']}」 {a['no']} {a['title']} 조항이 따르도록 한 다른 조항에 정해진 수치 기준은 얼마인가?")
            c = chunks[b["chunks"][0]]
            i = max(lim["sentence"].find(f"{lim['value']:g}"), 0)
            ev = "".join(lim["sentence"][max(0, i - 20):i + 14].split())
            out.append(self.item(q, {"value": lim["value"], "unit": lim["unit"]}, [ev], c["title"], c["code"],
                                 from_clause=a["no"], to_clause=b["no"]))
        rng = random.Random(self.cfg.at("benchmark.seed"))
        rng.shuffle(out)
        return out[:self.p.get("max_items")]
