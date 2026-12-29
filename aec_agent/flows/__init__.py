"""Flows: which pipeline stages run, how they are joined and what settings they get.

A flow is one JSON file in config/flows:
    {"stages": {"corpus": {"pos": [x, y], "settings": {"corpus.max_chars": 700}}}, "links": [["prepare", "corpus"]]}
Only settings listed in config/flow_settings.json can be changed. The default flow is the
pipeline as configured. Any other flow works in a folder and a graph of its own, so trying
something out never touches the data the agent is answering from.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
from graphlib import TopologicalSorter
from pathlib import Path

from ..config import ROOT, Config, load_data
from ..pipeline import STAGES, Pipeline
from ..telemetry import PerfLog

DEFAULT = "default"
NAME = re.compile(r"[0-9A-Za-z가-힣_-]{1,40}")
RESULTS = ("synthetic", "corpus", "graph", "index", "benchmark", "datasets", "evaluation")


class FlowError(ValueError):
    """`code` names the text the page shows; `info` fills it in."""

    def __init__(self, code: str, **info):
        super().__init__(f"{code} {info}" if info else code)
        self.code, self.info = code, info


def _step(cur, key: str):
    """One step into the settings. A list of typed specs, such as datasets, is entered by type."""
    if isinstance(cur, list):
        return next((x for x in cur if x.get("type") == key), None)
    return cur.get(key) if isinstance(cur, dict) else None


def lookup(cfg, dotted: str):
    for k in dotted.split("."):
        cfg = _step(cfg, k)
    return cfg


def names(value) -> list[str]:
    """What can be ticked in a set of parts: the keys of a dict, the types of a list."""
    return [x["type"] for x in value] if isinstance(value, list) else list(value)


class Flows:
    def __init__(self, cfg: Config):
        self.cfg = cfg.get("flow_base") or cfg
        self.dir = (ROOT / self.cfg.at("flows.folder")).resolve()
        self.fields = {s: f for s, f in load_data(self.cfg.at("flows.settings")).items() if not s.startswith("_")}

    # ------------------------------------------------------------- files
    def _file(self, name: str) -> Path:
        if not NAME.fullmatch(name or ""):
            raise FlowError("flow.name")
        return self.dir / f"{name}.json"

    def names(self) -> list[str]:
        return [DEFAULT, *sorted(p.stem for p in self.dir.glob("*.json") if p.stem != DEFAULT and NAME.fullmatch(p.stem))]

    def load(self, name: str) -> dict:
        path = self._file(name)
        if not path.exists():
            raise FlowError("flow.missing", name=name)
        return self.clean(json.loads(path.read_text(encoding="utf-8")))

    def save(self, name: str, flow: dict) -> dict:
        path = self._file(name)
        if name == DEFAULT:
            raise FlowError("flow.default")
        flow = self.clean(flow)
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(flow, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        return flow

    def delete(self, name: str) -> None:
        path = self._file(name)
        if name == DEFAULT:
            raise FlowError("flow.default")
        if not path.exists():
            raise FlowError("flow.missing", name=name)
        cfg = self.config(name, {"stages": {}, "links": []})
        path.unlink()
        shutil.rmtree(self.workspace(name), ignore_errors=True)
        from ..graph import GRAPHS
        GRAPHS.create(cfg.at("graph.backend"), cfg["graph"]).drop()

    # ------------------------------------------------------------ checks
    def clean(self, flow) -> dict:
        """The flow with nothing but what a flow may hold. Raises on anything that is not one."""
        try:
            stages, links = flow["stages"], flow.get("links", [])
            out = {"stages": {}, "links": []}
            for s, x in stages.items():
                if s not in Pipeline.ORDER:
                    raise FlowError("flow.stage", stage=str(s)[:40])
                a, b = (round(float(v)) for v in x.get("pos", (0, 0)))
                out["stages"][s] = {"pos": [a, b], "settings": {k: self._value(s, k, v) for k, v in x.get("settings", {}).items()}}
            for a, b in links:
                if a not in stages or b not in stages or a not in STAGES.get(b).needs:
                    raise FlowError("flow.link", a=str(a)[:40], b=str(b)[:40])
                if [a, b] not in out["links"]:
                    out["links"].append([a, b])
            return out
        except (KeyError, TypeError, AttributeError, OverflowError) as e:
            raise FlowError("flow.format") from e
        except ValueError as e:
            raise e if isinstance(e, FlowError) else FlowError("flow.format") from e

    def _value(self, stage: str, key: str, v):
        f = next((f for f in self.fields.get(stage, []) if f["key"] == key), None)
        if not f:
            raise FlowError("flow.key", key=str(key)[:60])
        kind, ok = f["kind"], False
        if kind == "bool":
            ok = isinstance(v, bool)
        elif kind in ("int", "number"):
            ok = type(v) in ((int,) if kind == "int" else (int, float)) and f["min"] <= v <= f["max"]
        elif kind == "choice":
            ok = v in f["options"] or v == lookup(self.cfg, key)
        elif kind == "pick":
            ok = isinstance(v, list) and v and set(v) <= set(names(lookup(self.cfg, key)))
        if not ok:
            raise FlowError("flow.value", key=key)
        return v

    def problems(self, flow: dict) -> list[dict]:
        """What keeps a well-formed flow from running."""
        out, links = [], {tuple(x) for x in flow["links"]}
        if not flow["stages"]:
            out.append({"code": "flow.empty"})
        for s in flow["stages"]:
            for need in STAGES.get(s).needs:
                if need in flow["stages"]:
                    if (need, s) not in links:
                        out.append({"code": "flow.need", "stage": s, "need": need})
                elif not all(p.exists() for p in STAGES.create(need, self.cfg).outputs()):
                    out.append({"code": "flow.need_output", "stage": s, "need": need})
        base = flow["stages"].get("evaluate", {}).get("settings", {}).get("evaluation.systems")
        if base and self.cfg.at("evaluation.baseline") not in base:
            out.append({"code": "flow.baseline", "stage": "evaluate", "need": self.cfg.at("evaluation.baseline")})
        return out

    def order(self, flow: dict) -> list[str]:
        before = {s: {a for a, b in flow["links"] if b == s} for s in flow["stages"]}
        rank = {s: i for i, s in enumerate(Pipeline.ORDER)}
        sorter, out = TopologicalSorter(before), []
        sorter.prepare()
        while sorter.is_active():
            for s in sorted(sorter.get_ready(), key=rank.get):
                out.append(s)
                sorter.done(s)
        return out

    # ----------------------------------------------------------- running
    def workspace(self, name: str) -> Path:
        out = self.cfg.path("output")
        return out if name == DEFAULT else out / "flows" / name

    def config(self, name: str, flow: dict | None = None) -> Config:
        """The project's settings with this flow's laid over them."""
        flow = flow or self.load(name)
        out = Config(copy.deepcopy(dict(self.cfg)))
        for s in flow["stages"].values():
            for key, value in s["settings"].items():
                *head, last = key.split(".")
                box = lookup(out, ".".join(head)) if head else out
                if isinstance(box[last], list) and box[last] and isinstance(box[last][0], dict):
                    box[last] = [x for x in box[last] if x["type"] in value]
                elif isinstance(box[last], dict):
                    box[last] = {k: v for k, v in box[last].items() if k in value}
                else:
                    box[last] = value
        if name != DEFAULT:
            out["paths"]["output"] = str(self.workspace(name))
            out["graph"]["name"] += "_" + hashlib.sha1(name.encode()).hexdigest()[:8]
        out["flow"], out["flow_base"] = name, self.cfg
        return out

    def seed(self, name: str) -> bool:
        """Start a new workspace from the current results, so only what a setting changes is built again."""
        space, src = self.workspace(name), self.cfg.path("output")
        if name == DEFAULT or (space / "state.json").exists():
            return False
        tmp = space.with_name(space.name + ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for d in RESULTS:
            if (src / d).exists():
                shutil.copytree(src / d, tmp / d, ignore=shutil.ignore_patterns("*.replaced-*"))
        if (src / "state.json").exists():
            shutil.copy(src / "state.json", tmp / "state.json")
        shutil.rmtree(space, ignore_errors=True)
        tmp.replace(space)
        return True

    # -------------------------------------------------------- for the page
    def status(self, name: str, flow: dict) -> dict[str, dict]:
        """State of each stage. Before a first run this is what the current results leave to do."""
        cfg = self.config(name, flow)
        if not (self.workspace(name) / "state.json").exists():
            cfg["paths"]["output"] = self.cfg["paths"]["output"]
        return {r["stage"]: r for r in Pipeline(cfg).status() if r["stage"] in flow["stages"]}

    def catalog(self) -> list[dict]:
        """Every stage there is, with the settings that may be changed and their present values."""
        slowest: dict[str, float] = {}
        for r in PerfLog(self.cfg).read("pipeline"):
            slowest[r["stage"]] = max(slowest.get(r["stage"], 0), r["seconds"])
        out = []
        for s in Pipeline.ORDER:
            fields = []
            for f in self.fields.get(s, []):
                v = lookup(self.cfg, f["key"])
                extra = {"options": names(v), "value": names(v)} if f["kind"] == "pick" else {"value": v}
                if f["kind"] == "choice":
                    extra["options"] = list(dict.fromkeys([v, *f["options"]]))
                fields.append({**f, **extra})
            out.append({"stage": s, "needs": list(STAGES.get(s).needs), "fields": fields, "slowest": slowest.get(s)})
        return out
