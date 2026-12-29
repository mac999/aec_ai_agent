"""Performance logs: one JSON line per request, stage run and evaluation.

A Meter is bound to the current request through a context variable, so model
clients can report calls without being handed the request.
"""
from __future__ import annotations

import collections
import contextvars
import json
import threading
import time
import uuid
from pathlib import Path

from .config import Config, read_jsonl

_current: contextvars.ContextVar["Meter | None"] = contextvars.ContextVar("meter", default=None)
_lock = threading.Lock()


class Meter:
    def __init__(self):
        self.id, self.started, self.calls = uuid.uuid4().hex[:12], time.time(), []
        self.first_token: float | None = None

    def __enter__(self):
        self._token = _current.set(self)
        return self

    def __exit__(self, *exc):
        _current.reset(self._token)

    def seconds(self) -> float:
        return round(time.time() - self.started, 3)


def record_call(**call) -> None:
    """Called by model clients; a no-op outside a request."""
    m = _current.get()
    if m is not None:
        m.calls.append(call)


def mark_first_token() -> None:
    m = _current.get()
    if m is not None and m.first_token is None:
        m.first_token = m.seconds()


class PerfLog:
    def __init__(self, cfg: Config):
        self.dir, self.opt = cfg.path("output") / "logs", cfg["logging"]

    def write(self, kind: str, row: dict) -> None:
        if not self.opt["enabled"]:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}, ensure_ascii=False)
        with _lock, open(self.dir / f"{kind}.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def request(self, meter: Meter, source: str, question: str, result: dict | None, error: str = "") -> None:
        r = result or {}
        row = {"id": meter.id, "source": source, "seconds": meter.seconds(), "first_token": meter.first_token,
               "steps": {t["step"]: t["seconds"] for t in r.get("trace", [])}, "calls": meter.calls,
               "images": r.get("images", 0), "sources": len(r.get("sources", [])),
               "verdicts": dict(collections.Counter(v["verdict"] for v in r.get("verdicts", []))),
               "ghost": len(r.get("checks", {}).get("ghost", [])),
               "loose_numbers": len(r.get("checks", {}).get("unsupported_numbers", [])),
               "question_chars": len(question), "error": error}
        if self.opt["store_questions"]:
            row["question"] = question
        self.write("requests", row)

    def read(self, kind: str) -> list[dict]:
        p: Path = self.dir / f"{kind}.jsonl"
        return read_jsonl(p) if p.exists() else []


def percentile(xs: list[float], q: float) -> float | None:
    """Linear interpolation between the closest ranks."""
    if not xs:
        return None
    xs, k = sorted(xs), (len(xs) - 1) * q
    lo = int(k)
    return round(xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (k - lo), 3)


def summarise(rows: list[dict]) -> dict:
    """Latency by step and throughput by model, over finished requests."""
    ok = [r for r in rows if not r["error"]]

    def dist(xs):
        xs = [x for x in xs if x is not None]
        return {"n": len(xs), "p50": percentile(xs, .5), "p95": percentile(xs, .95), "max": max(xs, default=None)}
    steps = dict.fromkeys(s for r in ok for s in r["steps"])
    models = collections.defaultdict(list)
    for r in ok:
        for c in r["calls"]:
            if c["kind"] == "failed":
                continue
            models[(c["model"], c["kind"])].append(c)
    return {"requests": len(rows), "errors": len(rows) - len(ok),
            "model_failures": sum(c["kind"] == "failed" for r in ok for c in r["calls"]), "total": dist([r["seconds"] for r in ok]),
            "first_token": dist([r["first_token"] for r in ok]),
            "steps": {s: dist([r["steps"].get(s) for r in ok]) for s in steps},
            "models": [{"model": m, "kind": k, "calls": len(cs), "p50": percentile([c["seconds"] for c in cs], .5),
                        "input_tokens": sum(c.get("input_tokens") or 0 for c in cs),
                        "output_tokens": sum(c.get("output_tokens") or 0 for c in cs),
                        "tokens_per_second": percentile([c["output_tokens"] / c["seconds"] for c in cs
                                                         if c.get("output_tokens") and c["seconds"] > 0], .5)}
                       for (m, k), cs in models.items()]}
