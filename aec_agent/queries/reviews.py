"""Answer keys beside what each system answered, so a person can judge both."""
from __future__ import annotations

import re
import threading
from pathlib import Path

from ..config import Config, read_jsonl
from ..evaluation import Evaluator
from ..glyphs import clean, clean_all
from ..usecases import key_path
from . import NotFound


class Review:
    """Reads the evaluation files, and reads them again after a new run."""

    def __init__(self, cfg: Config, lib):
        self.cfg, self.lib, self.stamp, self.lock = cfg, lib, None, threading.Lock()

    def _files(self):
        d = self.cfg.path("output") / "evaluation"
        return {s: d / f"{s}.jsonl" for s in self.cfg.at("evaluation.systems") if (d / f"{s}.jsonl").exists()}

    def _load(self) -> "Review":
        files = self._files()
        keys = sorted(self.cfg.path("answer_keys").glob("*.jsonl"))
        stamp = tuple(p.stat().st_mtime_ns for p in (*files.values(), *keys))
        with self.lock:
            if stamp != self.stamp:
                ev = Evaluator(self.cfg)
                self.items = {i["id"]: i for items in ev.items.values() for i in items}
                self.titles = {u: s["title"] for u, s in ev.specs.items()}
                self.graders = {u: s["grader"] for u, s in ev.specs.items()}
                self.runs = {s: {r["id"]: {**r, "right": ev.grade(r, self.items[r["id"]])} for r in read_jsonl(p) if r["id"] in self.items}
                             for s, p in files.items()}
                self.stamp = stamp
        return self

    def rows(self, usecase: str) -> list[dict]:
        return [{"id": i["id"], "usecase": i["usecase"], "question": clean(i["question"]), "gold": i["gold"], "image": bool(i.get("image")),
                 "right": {s: r[i["id"]]["right"] for s, r in self.runs.items() if i["id"] in r}}
                for i in self._load().items.values() if usecase in ("all", i["usecase"])]

    def source(self, item: dict) -> dict | None:
        """The passage the key was taken from."""
        clause, want = item["meta"].get("clause"), [re.sub(r"\s+", "", clean(s)) for s in item["evidence"]]
        for r in self.lib.rows:
            if r["title"] == item["doc"] and (r["clause"] == clause if clause else any(w in re.sub(r"\s+", "", r["text"]) for w in want)):
                return r
        return None

    def item(self, id: str) -> dict:
        items = self._load().items
        if id not in items:
            raise NotFound(id)
        return items[id]

    def image(self, id: str) -> Path:
        name, root = self.item(id).get("image"), key_path(self.cfg, "x").parent.resolve()
        path = (root / name).resolve() if name else None
        if not path or not path.is_relative_to(root) or not path.is_file():
            raise NotFound(id)
        return path

    def detail(self, id: str) -> dict:
        """The key, the passage behind it and every answer. Passages are whole corpus rows."""
        it = self.item(id)
        answers = []
        for s, rows in self.runs.items():
            if r := rows.get(id):
                answers.append({"system": s, **{k: r.get(k) for k in ("right", "answer", "verdicts", "rank", "seconds", "error", "ghost")},
                                "sources": [self.lib.by_id[i] for i in r.get("source_ids") or [] if i in self.lib.by_id]})
        return clean_all({"id": id, "usecase": it["usecase"], "title": self.titles[it["usecase"]], "grader": self.graders[it["usecase"]],
                          "question": it["question"], "gold": it["gold"], "doc": it["doc"], "image": bool(it.get("image")), "evidence": it["evidence"],
                          "sheet": it["meta"].get("sheet"), "source": self.source(it), "answers": answers})
