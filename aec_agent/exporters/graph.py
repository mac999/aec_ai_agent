"""Bulk-load CSV for a graph database: one file per node label and relation."""
import collections
import csv
import json

from ..config import read_jsonl
from . import EXPORTERS, Exporter


@EXPORTERS.register("graph")
class GraphCsv(Exporter):
    def export(self):
        nodes, edges = (read_jsonl(self.out / "graph" / f"{n}.jsonl") for n in ("nodes", "edges"))
        self.dir.mkdir(parents=True, exist_ok=True)
        label, groups = {n["id"]: n["label"] for n in nodes}, collections.defaultdict(list)
        for n in nodes:
            groups["node_" + n["label"]].append({k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v
                                                 for k, v in n.items() if k != "label"})
        for e in edges:
            groups[f"edge_{label[e['src']]}_{e['rel']}_{label[e['dst']]}"].append({"src": e["src"], "dst": e["dst"]})
        for name, rows in groups.items():
            with open(self.dir / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
                w.writeheader()
                w.writerows(rows)
        return {"nodes": len(nodes), "edges": len(edges), "files": len(groups)}
