"""The live graph as a person walks it: lists, one node, a neighbourhood, and the ontology."""
from __future__ import annotations

import csv
import re
from pathlib import Path

from ..config import Config
from . import NotFound

SHOWN = ("id", "label", "title", "doc_title", "no", "value", "unit", "qualifier", "in_corpus", "current")


def neighbourhood(graph, start: str, hops: int = 1, per: int = 8, rels: list[str] | None = None, max_nodes: int = 220) -> dict | None:
    """Breadth first, at most `per` neighbours for each relation of a node, so a hub cannot fill the picture.

    A node that was opened carries `hidden`: how many of its neighbours are left out.
    """
    first = graph.around(start, per)
    if not first:
        return None
    nodes, edges, hidden = {start: {**first["node"], "hop": 0}}, {}, {}
    level, cut = [start], False
    for hop in range(1, hops + 1):
        nxt = []
        for id in level:
            links = [x for x in (first if id == start else graph.around(id, per))["links"] if not rels or x["rel"] in rels]
            for link in links:
                for n in link["nodes"]:
                    if n["id"] not in nodes:
                        if len(nodes) >= max_nodes:
                            cut = True
                            continue
                        nodes[n["id"]] = {**n, "hop": hop}
                        nxt.append(n["id"])
                    edges[(id, link["rel"], n["id"]) if link["out"] else (n["id"], link["rel"], id)] = None
            hidden[id] = links
        level = nxt
    # Counted last: a neighbour cut from one list may have come in through another node.
    for id, links in hidden.items():
        seen = {(rel, a == id, b if a == id else a) for a, rel, b in edges if id in (a, b)}
        hidden[id] = sum(max(0, x["total"] - sum(r == x["rel"] and o == x["out"] for r, o, _ in seen)) for x in links)
    return {"start": start, "cut": cut, "edges": [{"src": a, "rel": r, "dst": b} for a, r, b in edges],
            "nodes": [{**{k: n[k] for k in SHOWN if n.get(k) is not None}, "hop": n["hop"], **({"hidden": hidden[i]} if i in hidden else {})}
                      for i, n in nodes.items()]}


def schema(folder: Path, stats: dict) -> dict:
    """The ontology: node types and which relation joins which, counted from the exported edge files."""
    edges = []
    for p in sorted(folder.glob("edge_*.csv")):
        if m := re.fullmatch(r"edge_([A-Za-z]+)_([A-Z_]+)_([A-Z][A-Za-z]*)", p.stem):
            with open(p, encoding="utf-8", newline="") as f:
                edges.append({"src": m[1], "rel": m[2], "dst": m[3], "count": sum(1 for _ in csv.reader(f)) - 1})
    return {"nodes": [{"id": k, "label": k, "count": n} for k, n in stats["nodes"].items()], "edges": edges}


class GraphQueries:
    def __init__(self, cfg: Config, graph, passages: dict[str, dict]):
        self.graph, self.passages, self.view = graph, passages, cfg["web"]
        self.exported = cfg.path("output") / "datasets" / "graph"

    def cited(self, ids: list[str]) -> dict:
        """What joins the clauses an answer used."""
        n = self.view["references"]
        g = self.graph.subgraph(ids[:n["clauses"]], n["fetched"]) if ids else {"nodes": [], "edges": []}
        return {"nodes": [{k: v for k, v in x.items() if k != "chunks"} for x in g["nodes"]], "edges": g["edges"]}

    def network(self, id: str, hops: int, per: int, rels: list[str]) -> dict:
        got = neighbourhood(self.graph, id, hops, per, rels, self.view["map"]["max_nodes"])
        if not got:
            raise NotFound(id)
        return got

    def node(self, id: str) -> dict:
        """A node, its neighbours by relation and, for a clause, its first passage."""
        got = self.graph.around(id)
        if not got:
            raise NotFound(id)
        return {**got, "passage": next((self.passages[c] for c in got["node"].get("chunks") or [] if c in self.passages), None)}

    def schema(self) -> dict:
        return schema(self.exported, self.graph.stats())
