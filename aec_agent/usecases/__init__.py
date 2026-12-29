"""Use cases: how answer-key items are built, and how answers are graded.

Adding one takes a JSON file in config/usecases naming a builder and a grader.
Item: {id, usecase, question, gold, evidence: [text spans], doc, code, meta}.
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from pathlib import Path

from ..config import ROOT, Config, load_data
from ..registry import Registry

BUILDERS = Registry("item builder", __name__)


class ItemBuilder(ABC):
    def __init__(self, cfg: Config, spec: dict):
        self.cfg, self.spec, self.p = cfg, spec, spec.get("params", {})

    @abstractmethod
    def build(self) -> list[dict]: ...

    def item(self, question: str, gold: dict, evidence: list[str], doc: str = "", code: str = "", **meta) -> dict:
        key = hashlib.sha1(f"{self.spec['id']}\0{question}\0{gold}".encode()).hexdigest()[:12]
        return {"id": f"{self.spec['id']}-{key}", "usecase": self.spec["id"], "question": question, "gold": gold,
                "evidence": evidence, "doc": doc, "code": code, "meta": meta}


def load_usecases(cfg: Config) -> list[dict]:
    specs = [load_data(p) for p in sorted((ROOT / cfg["usecases"]).glob("*.json"))]
    return [s for s in specs if s.get("enabled", True)]


def key_path(cfg: Config, usecase: str) -> Path:
    return cfg.path("answer_keys") / f"{usecase}.jsonl"
