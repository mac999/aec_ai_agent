"""Records of the exported datasets.

A record becomes a list of labelled fields, named in config/web.json under
`datasets.fields`, so a new kind of file needs a line there and no code.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np

from ..config import Config
from ..llm import embed
from . import NotFound


def dig(row, path: str):
    for k in path.split("."):
        row = row.get(k) if isinstance(row, dict) else None
    return row


def record(part: str, n: int, row: dict, spec: dict, head_chars: int = 200) -> dict:
    """One dataset row as the page shows it. `n` is its line number in the file."""
    track = part.split("_", 1)[-1]
    if "messages" in row:
        fields = [{"label": m["role"], "text": m["content"], "look": "good" if m["role"] == "assistant" else "long"} for m in row["messages"]]
    else:
        fields = [{"label": label, "text": v, "look": look} for label, path, look in spec["fields"].get(track, []) if (v := dig(row, path)) not in (None, "", [])]
    if not fields:
        fields = [{"label": k, "text": v, "look": "plain"} for k, v in row.items()]
    body = row.get("payload", row)
    doc = body.get("title") or body.get("doc_id") or next(iter(body.get("source_doc_ids") or []), "")
    head = next((f["text"] for f in fields if f["look"] in ("plain", "long") and isinstance(f["text"], str)), "")
    if head.startswith(spec["passage_mark"]):                     # chat rows put the passage before the question
        head = head.rsplit("\n\n", 1)[-1]
    else:
        head = head.split("\n\n", 1)[0]
    return {"n": n, "id": body.get("id", ""), "head": head[:head_chars], "doc": doc,
            "tags": [str(x) for x in (body.get("clause"), body.get("task_type"), body.get("category"), body.get("published") or body.get("source_date")) if x],
            "fields": fields}


class Datasets:
    def __init__(self, cfg: Config):
        self.cfg, self.root, self.view = cfg, cfg.path("output") / "datasets", cfg["web"]
        self._read = functools.lru_cache(self.view["cache"]["dataset_files"])(self._read_file)

    @staticmethod
    def _read_file(path: Path, stamp: float) -> list[str]:
        with open(path, encoding="utf-8") as f:
            return [line for line in f if line.strip()]

    def _lines(self, path: Path) -> list[str]:
        """Lines of a file, read again when it changes."""
        return self._read(path, path.stat().st_mtime)

    def _record(self, kind: str, part: str, i: int, line: str) -> dict:
        rec = record(part, i + 1, json.loads(line), self.view["datasets"], self.view["limits"]["summary_chars"])
        return {**rec, "vector": self.vector_info(i)} if kind == "vector" and self.matrix() is not None else rec

    def parts(self, kind: str) -> dict[str, Path]:
        return {p.stem: p for p in sorted((self.root / kind).glob("*.jsonl"))}

    def summary(self) -> list[dict]:
        manifest = self.root / "manifest.json"
        kinds = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        return [{"kind": k, "counts": c, "parts": [{"name": n, "rows": len(self._lines(p))} for n, p in self.parts(k).items()]}
                for k, c in kinds.items()]

    def rows(self, kind: str, part: str, q: str, offset: int, limit: int) -> dict:
        # Only what the manifest lists; the name never becomes a path.
        path = self.parts(kind).get(part) if kind in {d["kind"] for d in self.summary()} else None
        if not path:
            raise NotFound(f"{kind}/{part}")
        words, all_ = q.lower().split(), self._lines(path)
        hits = [i for i, s in enumerate(all_) if all(w in s.lower() for w in words)] if words else range(len(all_))
        return {"total": len(hits), "rows": [self._record(kind, part, i, all_[i]) for i in hits[offset:offset + limit]]}

    # ---------------------------------------------------------------- vectors
    def matrix(self):
        p = self.root / "vector" / "vectors.npy"
        return np.load(p, mmap_mode="r") if p.exists() else None

    def vector_info(self, i: int) -> dict:
        v = np.asarray(self.matrix()[i])
        return {"dimension": len(v), "length": round(float(np.linalg.norm(v)), 4), "first": [round(float(x), 4) for x in v[:self.view["vectors"]["preview"]]]}

    def nearest(self, q: str = "", row: int | None = None) -> dict:
        """Closest vectors to a sentence, or to a record given by its number, by cosine."""
        m, path = self.matrix(), self.parts("vector").get("payload")
        if m is None or not path or (row is not None and not 1 <= row <= len(m)):
            raise NotFound("vector")
        row, limit = row and row - 1, self.view["vectors"]["results"]
        v = np.asarray(m[row]) if row is not None else embed([q], self.cfg["retrieval"])[0]
        scores = np.asarray(m @ v)
        best = [int(i) for i in np.argsort(-scores, kind="stable")[:limit + 1] if i != row][:limit]
        all_ = self._lines(path)
        return {"total": len(best), "rows": [{**self._record("vector", "payload", i, all_[i]), "score": round(float(scores[i]), 4)} for i in best]}
