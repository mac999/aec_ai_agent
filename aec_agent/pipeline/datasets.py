"""Export one dataset per purpose: fine-tuning, text search, vector DB, graph DB."""
import json

from ..exporters import EXPORTERS
from . import STAGES, Stage


@STAGES.register("datasets")
class Datasets(Stage):
    needs = ("synthesize", "corpus", "graph", "index", "benchmark")
    settings = ("datasets",)
    files = ("aec_agent/exporters/*.py",)

    def outputs(self):
        return [self.out / "datasets" / "manifest.json"]

    def run(self):
        done = {s["type"]: EXPORTERS.create(s["type"], self.cfg, s).export() for s in self.cfg["datasets"]}
        self.outputs()[0].write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
        return done
