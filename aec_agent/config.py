"""Settings loader. Every path is resolved against the project root."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Config(dict):
    """A dict with dotted lookup: cfg.at("llm.agent.model")."""

    def at(self, dotted: str, default=None):
        cur = self
        for k in dotted.split("."):
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    def override(self, changes: dict) -> "Config":
        """A deep copy with dotted keys replaced: {"retrieval.strategy": "bm25"}."""
        out = Config(copy.deepcopy(dict(self)))
        for dotted, value in changes.items():
            *head, last = dotted.split(".")
            cur = out
            for k in head:
                cur = cur[k]
            if last not in cur:
                raise KeyError(f"unknown setting: {dotted}")
            cur[last] = value
        return out

    def for_batch(self) -> "Config":
        """The same settings, pointed at the server that takes bulk work."""
        return self.override(self["batch"]["set"])

    def path(self, name: str) -> Path:
        p = Path(os.path.expanduser(self["paths"][name]))
        return p if p.is_absolute() else (ROOT / p).resolve()


def load_env(path: Path = ROOT / ".env") -> None:
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def load(path: str | Path | None = None, agent: str | None = None) -> Config:
    """Common settings with one agent profile laid over them. `agent` names a file in config/agents."""
    load_env()
    with open(path or ROOT / "config" / "config.json", encoding="utf-8") as f:
        cfg = Config(json.load(f))
    if agent:
        cfg["agent_profile"] = f"config/agents/{agent}.json"
    cfg["loaded_from"] = {"config": str(Path(path).resolve()) if path else "", "agent": agent or ""}
    cfg["profile"] = load_profile(cfg["agent_profile"])
    cfg["web"] = {**load_data(cfg["web"]["settings"]), **cfg["web"]}
    for dotted, value in cfg["profile"].get("settings", {}).items():
        *head, last = dotted.split(".")
        cur = cfg
        for k in head:
            cur = cur.setdefault(k, {})
        cur[last] = value
    return cfg


def load_profile(rel: str | Path) -> dict:
    """A profile may extend another: {"extends": "config/agents/road.json", "settings": {...}}."""
    p = load_data(rel)
    if "extends" not in p:
        return p
    base = load_profile(p["extends"])
    return {**base, **{k: v for k, v in p.items() if k != "extends"}, "settings": {**base.get("settings", {}), **p.get("settings", {})}}


def load_data(rel: str | Path):
    p = Path(rel)
    with open(p if p.is_absolute() else ROOT / p, encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp, n = path.with_suffix(path.suffix + ".tmp"), 0
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    tmp.replace(path)          # an interrupted run never leaves half a file
    return n
