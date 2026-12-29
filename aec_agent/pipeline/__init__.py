"""Stage base class and runner.

A stage declares its inputs and outputs. It is skipped while its outputs exist
and the fingerprint of its settings and upstream stages is unchanged.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from abc import ABC, abstractmethod
from pathlib import Path

from ..config import ROOT, Config
from ..registry import Registry
from ..telemetry import PerfLog

STAGES = Registry("stage", __name__)
log = logging.getLogger("aec")


class Stage(ABC):
    name = ""
    needs: tuple[str, ...] = ()       # upstream stages
    settings: tuple[str, ...] = ()    # config keys that change the result
    files: tuple[str, ...] = ()       # project files that change the result

    def __init__(self, cfg: Config):
        self.cfg, self.out = cfg, cfg.path("output")

    @abstractmethod
    def outputs(self) -> list[Path]: ...

    @abstractmethod
    def run(self) -> dict:
        """Do the work and return counts for the log."""

    def fingerprint(self, upstream: dict) -> str:
        h = hashlib.sha256(json.dumps([self.cfg.at(k) for k in self.settings], sort_keys=True,
                                      ensure_ascii=False, default=str).encode())
        for f in self.files:
            for p in sorted(ROOT.glob(f)):
                h.update(p.read_bytes())
        for n in self.needs:
            h.update(upstream.get(n, {}).get("fingerprint", "").encode())
        return h.hexdigest()[:16]


class Pipeline:
    ORDER = ("collect", "prepare", "synthesize", "corpus", "graph", "index", "benchmark", "datasets", "evaluate")

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.state_file = cfg.path("output") / "state.json"

    def state(self) -> dict:
        return json.loads(self.state_file.read_text(encoding="utf-8")) if self.state_file.exists() else {}

    def status(self) -> list[dict]:
        st, rows = self.state(), []
        for n in self.ORDER:
            s = STAGES.create(n, self.cfg)
            fresh = (st.get(n, {}).get("fingerprint") == s.fingerprint(st)
                     and all(p.exists() for p in s.outputs()))
            rows.append({"stage": n, "status": "done" if fresh else "stale" if n in st else "pending",
                         **{k: st.get(n, {}).get(k) for k in ("counts", "seconds", "finished_at")}})
        return rows

    def run(self, only: list[str] | None = None, force: bool = False, report=None) -> dict:
        """`report(stage, status, **info)` is told about every step."""
        report = report or (lambda *a, **k: None)
        st = self.state()
        for n in only or self.ORDER:
            s = STAGES.create(n, self.cfg)
            fp = s.fingerprint(st)
            if not force and st.get(n, {}).get("fingerprint") == fp and all(p.exists() for p in s.outputs()):
                log.info("%s: up to date", n)
                report(n, "skipped", counts=st[n].get("counts"))
                continue
            log.info("%s: running", n)
            report(n, "running", started=time.time())
            t0 = time.time()
            counts = s.run()
            st = self.state()          # another stage may have finished meanwhile
            st[n] = {"fingerprint": fp, "counts": counts, "seconds": round(time.time() - t0, 1),
                     "finished_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
            PerfLog(self.cfg).write("pipeline", {"stage": n, "seconds": st[n]["seconds"], "counts": counts})
            log.info("%s: done in %.1fs %s", n, st[n]["seconds"], counts)
            report(n, "done", seconds=st[n]["seconds"], counts=counts)
        return st
