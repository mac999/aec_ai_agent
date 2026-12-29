"""Answer keys. A key is written once and then frozen, so runs stay comparable."""
import hashlib
import json
import time
from graphlib import TopologicalSorter

from ..config import write_jsonl
from ..usecases import BUILDERS, key_path, load_usecases
from . import STAGES, Stage, log


@STAGES.register("benchmark")
class Benchmark(Stage):
    needs = ("synthesize", "graph")
    settings = ("benchmark",)
    files = ("config/usecases/*.json",)

    def outputs(self):
        return [self.cfg.path("answer_keys") / "manifest.json", *(key_path(self.cfg, s["id"]) for s in load_usecases(self.cfg))]

    def run(self):
        path = self.outputs()[0]
        manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        specs, counts = {s["id"]: s for s in load_usecases(self.cfg)}, {}
        for name in TopologicalSorter({i: s.get("after", []) for i, s in specs.items()}).static_order():
            s = specs[name]
            key, recipe = key_path(self.cfg, s["id"]), {k: s.get(k) for k in ("builder", "grader", "params")}
            if key.exists() and manifest.get(s["id"], {}).get("recipe") == recipe:
                counts[s["id"]] = manifest[s["id"]]["items"]
                continue
            items = list({i["id"]: i for i in BUILDERS.create(s["builder"], self.cfg, s).build()}.values())
            if not items:
                raise RuntimeError(f"{s['id']}: no items built")
            write_jsonl(key, items)
            manifest[s["id"]] = {"title": s["title"], "items": len(items), "recipe": recipe,
                                 "sha256": hashlib.sha256(key.read_bytes()).hexdigest(), "built_at": time.strftime("%Y-%m-%d")}
            counts[s["id"]] = len(items)
            path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            log.info("answer key %s: %d items", s["id"], len(items))
        return counts
