"""Training and retrieval datasets, written by gen_aec_syn_data."""
import collections
import json
import shutil
import time

from ..adapters.tools import GeneratorTool
from . import STAGES, Stage


@STAGES.register("synthesize")
class Synthesize(Stage):
    needs = ("prepare",)
    settings = ("synthesis",)

    def outputs(self):
        return [self.out / "synthetic" / "summary.json"]

    def _drop_outdated(self):
        """The generator skips documents it has output for, so changed ones are cleared first."""
        catalog = json.loads((self.cfg.path("docs") / "catalog.json").read_text(encoding="utf-8"))
        now, seen = {e["doc_id"]: e["sha256"] for e in catalog}, self.out / "synthetic" / "sources.json"
        old = json.loads(seen.read_text(encoding="utf-8")) if seen.exists() else now
        data = self.out / "synthetic" / "data"
        for doc in {*old, *now}:
            if old.get(doc) != now.get(doc):
                shutil.rmtree(data / doc, ignore_errors=True)
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(json.dumps(now, ensure_ascii=False, indent=1), encoding="utf-8")

    # Generator settings that change what is written, by their names in its config file.
    RECIPE = ("llm_backend", "ollama_model", "qa_per_chunk", "max_samples_per_doc", "dataset_mode")

    def _set_aside_other_recipe(self):
        """Output made with other settings is kept under another name; the generator would otherwise skip every document."""
        used, data = self.out / "synthetic" / "config.json", self.out / "synthetic" / "data"
        if used.exists() and data.exists():
            old, new = json.loads(used.read_text(encoding="utf-8")), GeneratorTool(self.cfg).config()
            if any(old.get(k) != new.get(k) for k in self.RECIPE):
                data.rename(data.with_name(f"data.replaced-{time.strftime('%Y%m%d-%H%M%S')}"))

    def run(self):
        self._set_aside_other_recipe()
        self._drop_outdated()
        GeneratorTool(self.cfg).generate()
        rows = collections.Counter()
        for p in (self.out / "synthetic" / "data").rglob("*.jsonl"):
            with open(p, encoding="utf-8") as f:
                rows[p.stem] += sum(1 for _ in f)
        if not rows:
            raise RuntimeError("the generator wrote no rows; see output/synthetic/generate.log")
        self.outputs()[0].write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        return dict(rows)
