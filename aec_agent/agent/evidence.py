"""Evidence: search, then follow the references of what was found."""
from __future__ import annotations

import re
from collections import Counter

import numpy as np

from ..clauses import CODE_REF
from ..config import Config, read_jsonl
from ..retrieval import RETRIEVERS


class EvidenceFinder:
    def __init__(self, cfg: Config, graph):
        out = cfg.path("output")
        self.cfg, self.graph = cfg["retrieval"], graph
        self.rows = read_jsonl(out / "corpus" / "chunks.jsonl")
        self.by_id = {r["id"]: i for i, r in enumerate(self.rows)}
        self.current = np.array([r["current"] for r in self.rows])
        self.codes = np.array([r["code"] for r in self.rows])
        self.retriever = RETRIEVERS.create(self.cfg["strategy"], self.cfg, out / "index")
        self.by_clause: dict[tuple, list[int]] = {}
        for i, r in enumerate(self.rows):
            self.by_clause.setdefault((r["title"], r["clause"]), []).append(i)

    def scope(self, query: str) -> np.ndarray:
        """Current editions only; a code named in the question narrows it to that standard."""
        named = [f"{m[1]} {m[2]} {m[3]} {m[4]}" for m in CODE_REF.finditer(query)]
        hit = np.isin(self.codes, named) & self.current if named else None
        return hit if hit is not None and hit.any() else self.current

    def search(self, query: str, k: int | None = None) -> list[dict]:
        k, out, per_clause = k or self.cfg["top_k"], [], Counter()
        for i, s in self.retriever.search(query, k * 4, self.scope(query)):
            r = self.rows[i]
            key = (r["doc_id"], r["clause"] or r["id"])
            if per_clause[key] < self.cfg["max_per_clause"] and len(out) < k:
                per_clause[key] += 1
                out.append({**r, "score": round(s, 4), "via": "search"})
        return out

    def clause(self, title: str, no: str, contains: list[str] = ()) -> list[dict]:
        """Chunks of one clause: the opening text, then the part holding the wanted row."""
        ids = self.by_clause.get((title, no), [])
        want = [i for i in ids if contains and any(all(w in line for w in contains) for line in self.rows[i]["text"].split("\n"))]
        return [{**self.rows[i], "score": 1.0, "via": "rule"} for i in dict.fromkeys([*ids[:1], *want[:1]])]

    @staticmethod
    def node_id(c: dict) -> str:
        return f"clause:{c['doc_id']}#{c['clause'] or c['id']}"

    def expand(self, hits: list[dict], query: str, limit: int = 3) -> tuple[list[dict], list[str]]:
        """Clauses the hits refer to, and standards they cite that the corpus lacks."""
        have, extra, absent = {h["id"] for h in hits}, [], []
        frontier = list(dict.fromkeys(self.node_id(h) for h in hits))
        for _ in range(self.cfg["hops"]):
            nxt = []
            for e in self.graph.neighbours(frontier, ["REFERS_TO"]):
                n = e["node"]
                if n["label"] == "Norm":
                    if not n.get("in_corpus"):
                        absent.append(n["title"])
                    continue
                nxt.append(n["id"])
                ids = [i for i in n.get("chunks", []) if i in self.by_id and i not in have]
                if ids:
                    # Of a long clause, keep the part that shares most words with the question.
                    words = set(re.findall(r"[가-힣]{2,}|\d+", query))
                    best = max(ids, key=lambda i: sum(w in self.rows[self.by_id[i]]["text"] for w in words))
                    have.add(best)
                    extra.append({**self.rows[self.by_id[best]], "score": 0.0, "via": "reference",
                                  "from": e["src"].split("#")[-1]})
            frontier = nxt
        return extra[:limit], list(dict.fromkeys(absent))[:5]
