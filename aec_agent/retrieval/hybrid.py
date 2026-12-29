"""Weighted reciprocal rank fusion of the lexical and dense rankings."""
from collections import defaultdict

from . import RETRIEVERS, Retriever


@RETRIEVERS.register("hybrid")
class Hybrid(Retriever):
    K = 20

    def __init__(self, cfg, index_dir):
        super().__init__(cfg, index_dir)
        w = cfg["dense_weight"]
        self.parts = [(RETRIEVERS.create("bm25", cfg, index_dir), 1 - w), (RETRIEVERS.create("dense", cfg, index_dir), w)]

    def search(self, query, k, mask=None):
        score = defaultdict(float)
        for r, w in self.parts:
            for rank, (i, _) in enumerate(r.search(query, self.cfg["candidates"], mask)):
                score[i] += w / (self.K + rank)
        return sorted(score.items(), key=lambda x: -x[1])[:k]
