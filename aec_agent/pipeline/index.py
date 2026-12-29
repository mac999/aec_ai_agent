"""Search indexes: BM25 postings and the vector matrix, row-aligned with chunks.jsonl."""
import hashlib

import numpy as np

from ..config import read_jsonl
from ..llm import embed
from ..retrieval import bm25, index_text
from . import STAGES, Stage, log


@STAGES.register("index")
class Index(Stage):
    needs = ("corpus",)
    settings = ("retrieval.embed_model",)
    files = ("aec_agent/retrieval/__init__.py", "aec_agent/retrieval/bm25.py")

    def outputs(self):
        return [self.out / "index" / n for n in ("bm25.npz", "vectors.npy", "keys.npy")]

    def run(self):
        d = self.out / "index"
        d.mkdir(parents=True, exist_ok=True)
        texts = [index_text(c) for c in read_jsonl(self.out / "corpus" / "chunks.jsonl")]
        bm25.build(texts, d)
        # Vectors are reused by content, so a small corpus change re-embeds only what changed.
        r = self.cfg["retrieval"]
        keys = np.array([hashlib.sha1(f"{r['embed_model']}\0{t}".encode()).hexdigest() for t in texts])
        old = {}
        if self.outputs()[1].exists() and self.outputs()[2].exists():
            old = dict(zip(np.load(self.outputs()[2]).tolist(), np.load(self.outputs()[1])))
        todo = [i for i, k in enumerate(keys) if k not in old]
        if todo:
            new = embed([texts[i][:3000] for i in todo], r, progress=lambda i, n: log.info("embedded %d/%d", i, n))
            old.update(zip(keys[todo].tolist(), new))
        np.save(self.outputs()[1], np.stack([old[k] for k in keys]))
        np.save(self.outputs()[2], keys)
        return {"chunks": len(texts), "embedded": len(todo)}
