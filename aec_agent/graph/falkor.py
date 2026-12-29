"""FalkorDB backend. Values always travel as query parameters."""
import collections
import re

from . import GRAPHS, GraphStore

NAME = re.compile(r"[A-Za-z_]+")


@GRAPHS.register("falkordb")
class FalkorGraph(GraphStore):
    BATCH = 1000

    def __init__(self, cfg):
        from falkordb import FalkorDB
        self.db, self.name = FalkorDB(host=cfg["host"], port=cfg["port"]), cfg["name"]
        self.g = self.db.select_graph(self.name)

    def load(self, nodes, edges):
        # Build beside the live graph and swap, so readers never see a partial load.
        tmp = self.db.select_graph(self.name + "_new")
        if self.name + "_new" in self.db.list_graphs():
            tmp.delete()
        by_label, by_rel = collections.defaultdict(list), collections.defaultdict(list)
        for n in nodes:
            by_label[n["label"]].append({k: v for k, v in n.items() if v is not None})
        for e in edges:
            by_rel[e["rel"]].append({"src": e["src"], "dst": e["dst"]})
        assert all(NAME.fullmatch(x) for x in (*by_label, *by_rel)), "bad label or relation name"
        tmp.query("CREATE INDEX FOR (n:Node) ON (n.id)")
        for label, rows in by_label.items():
            for i in range(0, len(rows), self.BATCH):
                tmp.query(f"UNWIND $rows AS r CREATE (n:Node:{label}) SET n = r", {"rows": rows[i:i + self.BATCH]})
        for rel, rows in by_rel.items():
            for i in range(0, len(rows), self.BATCH):
                tmp.query(f"UNWIND $rows AS r MATCH (a:Node {{id: r.src}}) MATCH (b:Node {{id: r.dst}}) "
                          f"CREATE (a)-[:{rel}]->(b)", {"rows": rows[i:i + self.BATCH]})
        if self.name in self.db.list_graphs():
            self.g.delete()
        self.db.connection.rename(self.name + "_new", self.name)
        self.g = self.db.select_graph(self.name)

    def drop(self):
        if self.name in self.db.list_graphs():
            self.g.delete()

    def neighbours(self, ids, rels, limit=50):
        r = self.g.ro_query("MATCH (a:Node)-[e]->(b:Node) WHERE a.id IN $ids AND type(e) IN $rels "
                            "RETURN a.id, type(e), b.id, b LIMIT $n", {"ids": ids, "rels": rels, "n": limit})
        return [{"src": a, "rel": t, "dst": b, "node": n.properties} for a, t, b, n in r.result_set]

    def stats(self):
        n = self.g.ro_query("MATCH (n) RETURN n.label, count(n)").result_set
        e = self.g.ro_query("MATCH ()-[e]->() RETURN type(e), count(e)").result_set
        return {"nodes": dict(n), "edges": dict(e)}

    def subgraph(self, ids, limit=60):
        r = self.g.ro_query("MATCH (a:Node)-[e]-(b:Node) WHERE a.id IN $ids "
                            "RETURN startNode(e), type(e), endNode(e) LIMIT $n", {"ids": ids, "n": limit})
        nodes, edges = {}, {}
        for a, t, b in r.result_set:
            nodes[a.properties["id"]], nodes[b.properties["id"]] = a.properties, b.properties
            edges[(a.properties["id"], t, b.properties["id"])] = None
        return {"nodes": list(nodes.values()), "edges": [{"src": a, "rel": t, "dst": b} for a, t, b in edges]}

    def _holds(self, var):
        hay = " + ' ' + ".join(f"coalesce({var}.{k}, '')" for k in self.SEARCHED)
        return f"all(w IN $words WHERE toLower({hay}) CONTAINS w)"

    def _page(self, match, returns, order, text, offset, limit, **params):
        params["words"] = text.lower().split()
        total = self.g.ro_query(f"{match} RETURN count(*)", params).result_set[0][0]
        rows = self.g.ro_query(f"{match} RETURN {returns} ORDER BY {order} SKIP $skip LIMIT $n",
                               {**params, "skip": offset, "n": limit}).result_set
        return total, rows

    def find(self, label, text="", offset=0, limit=20):
        total, rows = self._page(f"MATCH (n:Node) WHERE n.label = $label AND {self._holds('n')}", "n", "n.id", text, offset, limit, label=label)
        return {"total": total, "nodes": [n.properties for n, in rows]}

    def relations(self, rel, text="", offset=0, limit=20):
        total, rows = self._page(f"MATCH (a:Node)-[e]->(b:Node) WHERE type(e) = $rel AND ({self._holds('a')} OR {self._holds('b')})",
                                 "a, b", "a.id, b.id", text, offset, limit, rel=rel)
        return {"total": total, "edges": [{"src": a.properties, "dst": b.properties} for a, b in rows]}

    def around(self, id, limit=12):
        me = self.g.ro_query("MATCH (a:Node) WHERE a.id = $id RETURN a", {"id": id}).result_set
        if not me:
            return None
        links = []
        for out, pattern in ((True, "(a:Node)-[e]->(b:Node)"), (False, "(a:Node)<-[e]-(b:Node)")):
            r = self.g.ro_query(f"MATCH {pattern} WHERE a.id = $id WITH type(e) AS t, b ORDER BY b.id "
                                "RETURN t, count(b), collect(b)[0..$n]", {"id": id, "n": limit}).result_set
            links += [{"rel": t, "out": out, "total": n, "nodes": [b.properties for b in bs]} for t, n, bs in r]
        return {"node": me[0][0].properties, "links": sorted(links, key=lambda x: (x["rel"], x["out"]))}
