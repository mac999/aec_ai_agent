"""Purpose-built datasets. Each consumer reads its own folder under output/datasets."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..config import Config
from ..registry import Registry

EXPORTERS = Registry("dataset exporter", __name__)


class Exporter(ABC):
    def __init__(self, cfg: Config, spec: dict):
        self.cfg, self.spec, self.out = cfg, spec, cfg.path("output")
        self.dir = self.out / "datasets" / spec["type"]

    @abstractmethod
    def export(self) -> dict:
        """Write files under self.dir and return counts."""
