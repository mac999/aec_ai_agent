"""BM25 over Hangul character pairs: no morphological analyser, no missed particles."""
from __future__ import annotations

import json
import re
from collections import Counter

import numpy as np
from scipy import sparse

from . import RETRIEVERS, Retriever, top

WORD = re.compile(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)*")
K1, B = 1.2, 0.75


def tokens(text: str) -> list[str]:
    out = []
    for w in WORD.findall(text.lower()):
        out += [w[i:i + 2] for i in range(len(w) - 1)] if "가" <= w[0] <= "힣" and len(w) > 2 else [w]
    return out


def build(texts: list[str], path) -> None:
    vocab, rows, cols, vals, lens = {}, [], [], [], []
    for i, t in enumerate(texts):
        tf = Counter(tokens(t))
        lens.append(sum(tf.values()))
        for w, n in tf.items():
            rows.append(i), cols.append(vocab.setdefault(w, len(vocab))), vals.append(n)
    m = sparse.csr_matrix((np.array(vals, np.float32), (rows, cols)), shape=(len(texts), len(vocab)))
    df = np.bincount(m.indices, minlength=len(vocab))
    idf = np.log(1 + (len(texts) - df + 0.5) / (df + 0.5))
    norm = K1 * (1 - B + B * np.array(lens) / max(np.mean(lens), 1))
    row = np.repeat(np.arange(len(texts)), np.diff(m.indptr))
    m.data = (idf[m.indices] * m.data * (K1 + 1) / (m.data + norm[row])).astype(np.float32)
    sparse.save_npz(path / "bm25.npz", m.tocsc())
    (path / "bm25_vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")


@RETRIEVERS.register("bm25")
class BM25(Retriever):
    def __init__(self, cfg, index_dir):
        super().__init__(cfg, index_dir)
        self.m = sparse.load_npz(index_dir / "bm25.npz")
        self.vocab = json.loads((index_dir / "bm25_vocab.json").read_text(encoding="utf-8"))

    def search(self, query, k, mask=None):
        ids = [self.vocab[t] for t in set(tokens(query)) if t in self.vocab]
        if not ids:
            return []
        return [(i, s) for i, s in top(np.asarray(self.m[:, ids].sum(axis=1)).ravel(), k, mask) if s > 0]
