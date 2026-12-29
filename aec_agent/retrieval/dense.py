"""Cosine search over the exported vectors."""
import numpy as np

from ..llm import embed
from . import RETRIEVERS, Retriever, top


@RETRIEVERS.register("dense")
class Dense(Retriever):
    def __init__(self, cfg, index_dir):
        super().__init__(cfg, index_dir)
        self.m = np.load(index_dir / "vectors.npy")

    def search(self, query, k, mask=None):
        return top(self.m @ embed([query], self.cfg)[0], k, mask)
