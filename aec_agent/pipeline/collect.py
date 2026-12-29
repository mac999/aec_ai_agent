"""Download every source listed in sources.json."""
import json

from ..collectors import COLLECTORS
from ..config import load_data
from . import STAGES, Stage, log


@STAGES.register("collect")
class Collect(Stage):
    files = ("config/sources.json",)

    def outputs(self):
        return [self.cfg.path("raw") / "collected.json"]

    def run(self):
        raw, files, skipped = self.cfg.path("raw"), [], {}
        for spec in load_data(self.cfg["sources"]):
            try:
                recs = COLLECTORS.create(spec["type"], spec, raw).run()
            except Exception as e:
                if not spec.get("optional"):
                    raise RuntimeError(f"{spec['id']}: {e}") from e
                log.warning("skipped optional source %s: %s", spec["id"], e)
                skipped[spec["id"]] = str(e)
                continue
            files += [{**r, "category": spec["category"], "source_title": spec["title"],
                       **{k: spec[k] for k in ("rename", "caution") if k in spec}} for r in recs]
        raw.mkdir(parents=True, exist_ok=True)
        self.outputs()[0].write_text(json.dumps({"files": files, "skipped": skipped},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
        return {"files": len(files), "skipped": len(skipped)}
