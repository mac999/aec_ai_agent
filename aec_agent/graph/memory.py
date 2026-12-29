"""Dictionary-backed graph for tests and machines without a server."""
import collections

from . import GRAPHS, GraphStore


@GRAPHS.register("memory")
class MemoryGraph(GraphStore):
    def __init__(self, cfg=None):
        self.nodes, self.out, self.inc = {}, collections.defaultdict(list), collections.defaultdict(list)

    def load(self, nodes, edges):
        self.__init__()
        self.nodes = {n["id"]: n for n in nodes}
        for e in edges:
            if e["src"] in self.nodes and e["dst"] in self.nodes:
                self.out[e["src"]].append(e)
                self.inc[e["dst"]].append(e)

    def neighbours(self, ids, rels, limit=50):
        return [{"src": e["src"], "rel": e["rel"], "dst": e["dst"], "node": self.nodes[e["dst"]]}
                for i in ids for e in self.out[i] if e["rel"] in rels][:limit]

    def stats(self):
        return {"nodes": dict(collections.Counter(n["label"] for n in self.nodes.values())),
                "edges": dict(collections.Counter(e["rel"] for es in self.out.values() for e in es))}

    def subgraph(self, ids, limit=60):
        es = [e for i in ids for e in (*self.out[i], *self.inc[i])][:limit]
        keep = {x for e in es for x in (e["src"], e["dst"])} | {i for i in ids if i in self.nodes}
        return {"nodes": [self.nodes[i] for i in sorted(keep)],
                "edges": [{k: e[k] for k in ("src", "rel", "dst")} for e in es]}

    def _holds(self, n, text):
        hay = " ".join(str(n.get(k) or "") for k in self.SEARCHED).lower()
        return all(w in hay for w in text.lower().split())

    def find(self, label, text="", offset=0, limit=20):
        hits = sorted((n for n in self.nodes.values() if n["label"] == label and self._holds(n, text)), key=lambda n: n["id"])
        return {"total": len(hits), "nodes": hits[offset:offset + limit]}

    def relations(self, rel, text="", offset=0, limit=20):
        hits = [(self.nodes[e["src"]], self.nodes[e["dst"]]) for es in self.out.values() for e in es if e["rel"] == rel]
        hits = sorted((h for h in hits if self._holds(h[0], text) or self._holds(h[1], text)), key=lambda h: (h[0]["id"], h[1]["id"]))
        return {"total": len(hits), "edges": [{"src": a, "dst": b} for a, b in hits[offset:offset + limit]]}

    def around(self, id, limit=12):
        if id not in self.nodes:
            return None
        groups = collections.defaultdict(list)
        for out, es, end in ((True, self.out[id], "dst"), (False, self.inc[id], "src")):
            for e in es:
                groups[(e["rel"], out)].append(self.nodes[e[end]])
        return {"node": self.nodes[id], "links": [{"rel": r, "out": o, "total": len(ns), "nodes": sorted(ns, key=lambda n: n["id"])[:limit]}
                                                  for (r, o), ns in sorted(groups.items())]}
