"""Training rows in the layout kcbench/training reads, plus chat messages for other trainers.

Documents behind the answer keys are left out: a model trained on them would
be scored on what it memorised.
"""
import hashlib
from pathlib import Path

from ..clauses import CODE_REF
from ..config import read_jsonl, write_jsonl
from ..glyphs import clean_all
from ..usecases import load_usecases, key_path
from . import EXPORTERS, Exporter

TRACKS = {"sft": "sllm", "star": "star", "dpo": "dpo", "rlvr": "rlvr", "dapt": "dapt"}


def _code(name: str) -> str:
    m = CODE_REF.search(name.replace("_", " "))
    return " ".join(m.groups()[:4]) if m else ""


@EXPORTERS.register("finetune")
class Finetune(Exporter):
    def _benchmark_docs(self) -> tuple[set, set]:
        docs, codes = set(), set()
        for s in load_usecases(self.cfg):
            for it in read_jsonl(key_path(self.cfg, s["id"])):
                docs.add(it["doc"])
                codes.add(it["code"])
        return docs, codes - {""}

    def export(self):
        docs, codes = self._benchmark_docs() if self.spec["exclude_benchmark_docs"] else (set(), set())
        skip_tasks, counts = set(self.spec["exclude_tasks"]), {}
        folders = sorted({p.parent for p in (self.out / "synthetic" / "data").rglob("*_training_data.jsonl")})
        held = {f.name for f in folders if f.name in docs or _code(f.name) in codes}
        # Split by document, so near-duplicate rows never straddle the two sides.
        free = sorted((f for f in folders if f.name not in held), key=lambda f: hashlib.sha1(f.name.encode()).digest())
        n_valid = max(1, round(len(free) * self.spec["valid_share"])) if len(free) > 1 else 0
        for track, stem in TRACKS.items():
            train, valid = [], []
            for i, f in enumerate(free):
                src = f / f"{stem}_training_data.jsonl"
                side = valid if i < n_valid else train
                if src.exists():
                    side += [clean_all(r) for r in read_jsonl(src) if r.get("task_type") not in skip_tasks]
            counts[f"train_{track}"] = write_jsonl(self.dir / f"train_{track}.jsonl", train)
            counts[f"valid_{track}"] = write_jsonl(self.dir / f"valid_{track}.jsonl", valid)
            if track == "star":
                write_jsonl(self.dir / "train_chat.jsonl", map(self._chat, train))
        counts["held_out_documents"] = len(held)
        write_jsonl(Path(self.dir / "held_out_documents.jsonl"), ({"document": d} for d in sorted(held)))
        return counts

    @staticmethod
    def _chat(r: dict) -> dict:
        ctx = (r.get("input") or {}).get("context") or ""
        return {"messages": [{"role": "user", "content": (f"[조문]\n{ctx}\n\n" if ctx else "") + r["instruction"]},
                             {"role": "assistant", "content": (r.get("output") or {}).get("answer", "")}]}
