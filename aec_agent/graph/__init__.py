"""Graph storage. Both backends answer the same four questions."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..registry import Registry

GRAPHS = Registry("graph backend", __name__)


class GraphStore(ABC):
    @abstractmethod
    def load(self, nodes: list[dict], edges: list[dict]) -> None:
        """Replace the graph. Node: {id, label, ...props}; edge: {src, rel, dst, ...props}."""

    @abstractmethod
    def neighbours(self, ids: list[str], rels: list[str], limit: int = 50) -> list[dict]:
        """Outgoing edges of `ids`: [{src, rel, dst, node}]."""

    @abstractmethod
    def stats(self) -> dict: ...

    @abstractmethod
    def subgraph(self, ids: list[str], limit: int = 60) -> dict:
        """Nodes and edges around `ids`, for display."""

    def drop(self) -> None:
        """Remove the graph from its server, if it lives on one."""

    # Browsing, so a person can check what was loaded.
    SEARCHED = ("title", "doc_title", "no", "code", "sentence", "condition")

    @abstractmethod
    def find(self, label: str, text: str = "", offset: int = 0, limit: int = 20) -> dict:
        """Nodes of one label holding every word of `text`: {total, nodes}."""

    @abstractmethod
    def relations(self, rel: str, text: str = "", offset: int = 0, limit: int = 20) -> dict:
        """Edges of one type: {total, edges: [{src, dst}]} with whole nodes at both ends."""

    @abstractmethod
    def around(self, id: str, limit: int = 12) -> dict | None:
        """One node and its neighbours by relation: {node, links: [{rel, out, total, nodes}]}."""
