"""Vectors and payloads for a vector database, row-aligned."""
import json
import shutil

import numpy as np

from ..config import read_jsonl, write_jsonl
from . import EXPORTERS, Exporter


@EXPORTERS.register("vector")
class Vector(Exporter):
    def export(self):
        rows = read_jsonl(self.out / "corpus" / "chunks.jsonl")
        m = np.load(self.out / "index" / "vectors.npy")
        if len(m) != len(rows):
            raise RuntimeError("vectors are out of step with the corpus; run the index stage")
        keep = np.array([r["current"] for r in rows])
        self.dir.mkdir(parents=True, exist_ok=True)
        payload = [{k: r[k] for k in ("id", "title", "code", "clause", "category", "published", "url", "text",
                                      "source_id", "page_numbers", "provenance")}
                   for r in rows if r["current"]]
        if self.spec["format"] == "jsonl":            # one upsert record per line
            shutil.rmtree(self.dir)
            write_jsonl(self.dir / "points.jsonl", ({"id": p["id"], "vector": v.tolist(), "payload": p}
                                                    for p, v in zip(payload, m[keep])))
        else:
            np.save(self.dir / "vectors.npy", m[keep])
            write_jsonl(self.dir / "payload.jsonl", payload)
        (self.dir / "schema.json").write_text(json.dumps(
            {"model": self.cfg.at("retrieval.embed_model"), "dimension": int(m.shape[1]), "distance": "cosine",
             "normalised": True}, indent=1), encoding="utf-8")
        return {"vectors": int(keep.sum()), "dimension": int(m.shape[1])}
