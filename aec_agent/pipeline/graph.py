"""Graph RAG dataset: standards, clauses, references, limits and rule tables."""
from __future__ import annotations

import collections
import json

from ..clauses import limits, references
from ..config import read_jsonl, write_jsonl
from ..graph import GRAPHS
from ..ontology import Ontology
from . import STAGES, Stage


class GraphBuilder:
    """Collects nodes and edges once each."""

    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, None] = {}

    def node(self, id: str, label: str, **props) -> str:
        self.nodes.setdefault(id, {"id": id, "label": label, **props})
        return id

    def edge(self, src: str, rel: str, dst: str) -> None:
        if src != dst:
            self.edges[(src, rel, dst)] = None

    def rows(self):
        return list(self.nodes.values()), [{"src": a, "rel": r, "dst": b} for a, r, b in self.edges]


def build(chunks: list[dict], docs: list[dict], onto: Ontology) -> tuple[list[dict], list[dict]]:
    g = GraphBuilder()
    by_code, by_title = {}, {}
    for d in docs:
        nid = g.node("norm:" + d["doc_id"], "Norm", title=d["title"], code=d["code"], published=d["published"],
                     current=d["current"], in_corpus=True, origin=d["origin"], url=d["url"])
        if d["current"]:
            by_title[d["title"]] = nid
            if d["code"] and (d["code"] not in by_code or d["origin"] == "collected"):
                by_code[d["code"]] = nid
    for d in docs:
        nid = "norm:" + d["doc_id"]
        for old in d["replaces"]:
            g.edge(nid, "SUPERSEDES", g.node(f"norm:{old['title']}@{old['published']}", "Norm", title=old["title"],
                   code=d["code"], published=old["published"], current=False, in_corpus=False, url=old["url"]))
        if d["superseded_by"] in by_code:
            g.edge(by_code[d["superseded_by"]], "SUPERSEDES", nid)
    groups = collections.defaultdict(list)
    for c in chunks:
        groups[(c["doc_id"], c["clause"] or c["id"])].append(c)
    for (doc, no), cs in groups.items():
        cid = g.node(f"clause:{doc}#{no}", "Clause", no=cs[0]["clause"], title=cs[0]["clause_title"],
                     doc_title=cs[0]["title"], current=cs[0]["current"], chunks=list(dict.fromkeys(c["id"] for c in cs)))
        g.edge("norm:" + doc, "HAS_CLAUSE", cid)
    for (doc, no), cs in groups.items():
        cid, text = f"clause:{doc}#{no}", "\n".join(c["text"] for c in cs)
        for r in references(text, cs[0]["clause"].startswith("제")):
            if r["kind"] == "code":
                norm = by_code.get(r["code"]) or g.node("norm:" + r["code"], "Norm", title=r["code"], code=r["code"],
                                                        current=True, in_corpus=False)
                target = f"clause:{norm[5:]}#{r['clause']}"
                g.edge(cid, "REFERS_TO", target if r["clause"] and target in g.nodes else norm)
            elif r["kind"] == "law":
                g.edge(cid, "REFERS_TO", by_title.get(r["title"]) or
                       g.node("law:" + r["title"], "Norm", title=r["title"], code="", current=True, in_corpus=False))
            elif f"clause:{doc}#{r['clause']}" in g.nodes:
                g.edge(cid, "REFERS_TO", f"clause:{doc}#{r['clause']}")
        for i, lim in enumerate(limits(text)):
            g.edge(cid, "STATES", g.node(f"limit:{cid[7:]}:{i}", "Limit", **lim))
    rule_doc = next((d["doc_id"] for d in docs if d["title"] == onto.norm["title"]), None)
    for key, p in onto.properties.items():
        g.node("prop:" + key, "Property", title=p["label"], unit=p["unit"])
    for r in onto.requirements:
        rid = g.node("rule:" + r.id, "Requirement", title=f"{onto.label(r.property)} {onto.limit_text(r)}",
                     condition=onto.describe(r.when), op=r.op, unit=r.unit)
        g.edge(rid, "ABOUT", "prop:" + r.property)
        if f"clause:{rule_doc}#{r.clause}" in g.nodes:
            g.edge(f"clause:{rule_doc}#{r.clause}", "REQUIRES", rid)
    return g.rows()


@STAGES.register("graph")
class Graph(Stage):
    needs = ("corpus",)
    settings = ("graph",)
    files = ("config/ontology/*.json", "aec_agent/pipeline/graph.py", "aec_agent/graph/*.py")

    def outputs(self):
        return [self.out / "graph" / "nodes.jsonl", self.out / "graph" / "edges.jsonl"]

    def run(self):
        docs = json.loads((self.out / "corpus" / "documents.json").read_text(encoding="utf-8"))
        nodes, edges = build(read_jsonl(self.out / "corpus" / "chunks.jsonl"), docs, Ontology(self.cfg["ontology"]))
        write_jsonl(self.outputs()[0], nodes)
        write_jsonl(self.outputs()[1], edges)
        store = GRAPHS.create(self.cfg.at("graph.backend"), self.cfg["graph"])
        store.load(nodes, edges)
        return store.stats()
