"""Search strategies. Each returns (row, score) pairs over the same corpus."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from ..registry import Registry

RETRIEVERS = Registry("retriever", __name__)


def index_text(c: dict) -> str:
    """What is indexed for a chunk: where it sits, then what it says."""
    return f"{c['title']} {' '.join(c['path'])} {c['clause']} {c['clause_title']}\n{c['text']}"


class Retriever(ABC):
    def __init__(self, cfg: dict, index_dir: Path):
        self.cfg, self.dir = cfg, index_dir

    @abstractmethod
    def search(self, query: str, k: int, mask: np.ndarray | None = None) -> list[tuple[int, float]]: ...


def top(scores: np.ndarray, k: int, mask: np.ndarray | None) -> list[tuple[int, float]]:
    if mask is not None:
        scores = np.where(mask, scores, -np.inf)
    k = min(k, len(scores))
    idx = np.argpartition(-scores, k - 1)[:k]
    idx = idx[np.argsort(-scores[idx], kind="stable")]
    return [(int(i), float(scores[i])) for i in idx if scores[i] > -np.inf]
