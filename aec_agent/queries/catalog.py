"""Summaries: pipeline state, documents, scores and performance logs."""
from __future__ import annotations

import json

from ..config import Config
from ..pipeline import Pipeline
from ..telemetry import PerfLog, summarise
from ..usecases import load_usecases


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


class Catalog:
    def __init__(self, cfg: Config, graph):
        self.cfg, self.graph, self.out = cfg, graph, cfg.path("output")

    def documents(self) -> list[dict]:
        return read_json(self.out / "corpus" / "documents.json", [])

    def overview(self) -> dict:
        return {"stages": Pipeline(self.cfg).status(), "datasets": read_json(self.out / "datasets" / "manifest.json", {}),
                "datasets_folder": f"{self.cfg['paths']['output']}/datasets", "graph": self.graph.stats(), "documents": self.documents()}

    def evaluation(self) -> dict:
        keys = read_json(self.cfg.path("answer_keys") / "manifest.json", {})
        return {"summary": read_json(self.out / "evaluation" / "summary.json", None),
                "usecases": [{**{k: s[k] for k in ("id", "title", "grader")}, "items": keys.get(s["id"], {}).get("items", 0)}
                             for s in load_usecases(self.cfg)]}

    def metrics(self) -> dict:
        perf, n = PerfLog(self.cfg), self.cfg["web"]["metrics"]

        def newest(rows, count):
            return rows[-count:][::-1]
        rows = [r for r in perf.read("requests") if not r["source"].startswith(n["skip_sources"])][-n["requests"]:]
        return {"summary": summarise(rows), "recent": newest(rows, n["recent"]), "stages": newest(perf.read("pipeline"), n["stages"]),
                "evaluations": newest(perf.read("evaluation"), n["evaluations"])}
