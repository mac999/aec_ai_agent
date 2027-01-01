"""Score systems on frozen answer keys and test the difference between them."""
from __future__ import annotations

import collections
import functools
import hashlib
import json
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import batch
from .agent import build_agent
from .config import ROOT, Config, read_jsonl, write_jsonl
from .telemetry import PerfLog, percentile
from .usecases import key_path, load_usecases
from .usecases.graders import GRADERS, evidence_rank
from .vision import load_images

log = logging.getLogger("aec")

# Passage fields that search, the rules and the model prompts read. The rest is only shown,
# so filling it in keeps old answers. test_shown_fields_do_not_reach_the_model guards the list.
ANSWER_FIELDS = ("id", "doc_id", "title", "code", "clause", "clause_title", "path", "text", "published", "current")


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided p-value for b wins against c losses on the same items."""
    n = b + c
    return 1.0 if not n else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)


class Evaluator:
    MAX_STREAK = 10

    def __init__(self, cfg: Config, build=None):
        self.cfg, self.e, self.build = cfg, cfg["evaluation"], build or build_agent
        self.dir = cfg.path("output") / "evaluation"
        self.specs = {s["id"]: s for s in load_usecases(cfg)}
        self.items = {u: read_jsonl(key_path(cfg, u)) for u in self.specs}

    def run_system(self, name: str) -> list[dict]:
        """Answers are kept per system; a rerun asks only what is missing or was changed."""
        spec = self.e["systems"][name]
        cfg = self.cfg.for_batch().override(spec["set"])
        wanted = {u: i for u, i in self.items.items() if u in spec.get("only", self.items)}
        recipe = json.dumps([{x: y for x, y in cfg[k].items() if x not in ("base_url", "max_concurrent")} for k in ("agent", "retrieval", "llm", "vision")], sort_keys=True, ensure_ascii=False)
        tag = hashlib.sha1((recipe + self._version(cfg)).encode()).hexdigest()[:10]
        path = self.dir / f"{name}.jsonl"
        old = {r["id"]: r for r in read_jsonl(path) if r["tag"] == tag and not r.get("error")} if path.exists() else {}
        todo = [i for items in wanted.values() for i in items if i["id"] not in old]
        log.info("%s: %d to run, %d kept", name, len(todo), len(old))
        rows = [old[i["id"]] for items in wanted.values() for i in items if i["id"] in old]
        if todo:
            if self.build is build_agent:
                batch.ensure(self.cfg)
            agent = self.build(cfg)

            def one(it):
                try:
                    r = agent.run(it["question"], images=self._images(cfg, it), source="eval:" + name)
                    if r["perf"]["model_failures"]:      # a fallback answer says nothing about the system
                        raise ConnectionError("a model did not answer")
                except Exception as e:
                    return {"id": it["id"], "usecase": it["usecase"], "tag": tag, "error": f"{type(e).__name__}: {e}"}
                return {"id": it["id"], "usecase": it["usecase"], "tag": tag, "answer": r["answer"],
                        "verdicts": r["verdicts"], "rank": evidence_rank(r["sources"], it), "sources": len(r["sources"]), "source_ids": [s.get("id") for s in r["sources"]],
                        "ghost": len(r["checks"]["ghost"]), "loose": len(r["checks"]["unsupported_numbers"]),
                        "seconds": round(sum(t["seconds"] for t in r["trace"]), 2)}
            with ThreadPoolExecutor(self.cfg.at("batch.workers")) as ex:
                streak = 0
                for n, r in enumerate(ex.map(one, todo), 1):
                    rows.append(r)
                    streak = streak + 1 if r.get("error") else 0
                    if streak >= self.MAX_STREAK:
                        write_jsonl(path, rows)
                        ex.shutdown(wait=False, cancel_futures=True)
                        raise RuntimeError(f"{name}: {streak} questions failed in a row ({r['error']}); nothing was scored")
                    if n % 50 == 0:
                        log.info("%s: %d/%d", name, n, len(todo))
                        write_jsonl(path, rows)
        write_jsonl(path, rows)
        return rows

    def _version(self, cfg: Config) -> str:
        """Code and corpus behind an answer; a change to either makes old answers unusable."""
        src = Path(__file__).parent
        rules = [src / "agent" / "parse.py", src / "checker.py", src / "ontology.py", src / "formulas.py", ROOT / cfg["ontology"]]
        files = [*sorted({*(src / "agent").glob("*.py")} - set(rules)), *sorted((src / "retrieval").glob("*.py")),
                 *(src / f"{n}.py" for n in ("vision", "llm", "clauses")),
                 *(rules if cfg.at("agent.use_rules") else [])]
        return "".join(hashlib.sha1(f.read_bytes()).hexdigest() for f in files if f.exists()) + self.corpus_version

    @functools.cached_property
    def corpus_version(self) -> str:
        path, h = self.cfg.path("output") / "corpus" / "chunks.jsonl", hashlib.sha1()
        for r in read_jsonl(path) if path.exists() else []:
            h.update(json.dumps([r.get(k) for k in ANSWER_FIELDS], ensure_ascii=False).encode())
        return h.hexdigest()

    @staticmethod
    def _images(cfg: Config, item: dict) -> list[bytes]:
        if not item.get("image"):
            return []
        return load_images((key_path(cfg, "x").parent / item["image"]).read_bytes(), cfg.at("vision.max_long_edge"))

    def grade(self, row: dict, item: dict) -> bool:
        if row.get("error"):
            return False
        # A verdict fixed in code is the system's answer; otherwise the prose is read.
        text = row["answer"]
        if self.specs[item["usecase"]]["grader"] == "verdict" and row["verdicts"]:
            text = row["verdicts"][0]["verdict"]
        return GRADERS[self.specs[item["usecase"]]["grader"]](text, item["gold"])

    def summarise(self, runs: dict[str, list[dict]]) -> dict:
        gold = {i["id"]: i for items in self.items.values() for i in items}
        right = {s: {r["id"]: self.grade(r, gold[r["id"]]) for r in rows} for s, rows in runs.items()}
        base, table = self.e["baseline"], []
        for u, items in [*self.items.items(), ("all", [i for x in self.items.values() for i in x])]:
            ids = {i["id"] for i in items}
            for s, rows in runs.items():
                rs = [r for r in rows if r["id"] in ids]
                if not rs or (u == "all" and len(rs) < len(ids)):    # a partial system has no overall score
                    continue
                k, n = sum(right[s][r["id"]] for r in rs), len(rs)
                lo, hi = wilson(k, n)
                cell = {"usecase": u, "system": s, "n": n, "correct": k, "accuracy": round(k / n, 6) if n else 0,
                        "low": round(lo, 4), "high": round(hi, 4),
                        "evidence_hit": round(sum((r.get("rank") or 99) <= self.e["hit_k"] for r in rs) / n, 4) if n else 0,
                        "evidence_any": round(sum(bool(r.get("rank")) for r in rs) / n, 4) if n else 0,
                        "seconds": percentile([r["seconds"] for r in rs if "seconds" in r], .5),
                        "seconds_p95": percentile([r["seconds"] for r in rs if "seconds" in r], .95),
                        "ghost": sum(r.get("ghost", 0) for r in rs), "errors": sum(bool(r.get("error")) for r in rs)}
                if base in runs and s != base:
                    pair = collections.Counter((right[s][i], right[base][i]) for i in ids if i in right[s] and i in right[base])
                    cell.update(wins=pair[(True, False)], losses=pair[(False, True)],
                                p=round(mcnemar(pair[(True, False)], pair[(False, True)]), 5))
                table.append(cell)
        return {"baseline": base, "keys": {u: len(i) for u, i in self.items.items()}, "table": table,
                "titles": {u: s["title"] for u, s in self.specs.items()}}

    def run(self) -> dict:
        try:
            runs = {s: self.run_system(s) for s in self.e["systems"]}
        finally:
            batch.stop_started()
        out = self.summarise(runs)
        (self.dir / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        # One line per run, so scores can be followed across changes.
        PerfLog(self.cfg).write("evaluation", {
            "keys": {u: hashlib.sha256(key_path(self.cfg, u).read_bytes()).hexdigest()[:12] for u in self.items},
            "systems": {s: {"accuracy": {c["usecase"]: c["accuracy"] for c in out["table"] if c["system"] == s},
                            "settings": self.e["systems"][s]} for s in runs}})
        (self.dir / "report.md").write_text(self.report(out), encoding="utf-8")
        return out

    def report(self, out: dict) -> str:
        systems = list(self.e["systems"])
        cells = {(c["usecase"], c["system"]): c for c in out["table"]}
        lines = ["# Evaluation", "", f"Baseline for the paired test: `{out['baseline']}`. "
                 "Accuracy, with evidence hit rate in parentheses. * marks p < 0.05 against the baseline.", "",
                 "| Use case | n | " + " | ".join(systems) + " |", "|---|---:|" + "---:|" * len(systems)]
        for u in [*out["keys"], "all"]:
            row = [f"{c['accuracy']:.3f} ({c['evidence_any']:.2f})" + ("*" if c.get("p", 1) < 0.05 else "")
                   if c else "-" for c in (cells.get((u, s)) for s in systems)]
            lines.append(f"| {u} | {max(cells[k]['n'] for k in cells if k[0] == u)} | " + " | ".join(row) + " |")
        lines += ["", "| Median seconds (p95) | " + " | ".join(systems) + " |", "|---|" + "---:|" * len(systems),
                  "| all | " + " | ".join(f"{cells[('all', s)]['seconds']} ({cells[('all', s)]['seconds_p95']})" if ('all', s) in cells else "-" for s in systems) + " |"]
        return "\n".join(lines) + "\n"
