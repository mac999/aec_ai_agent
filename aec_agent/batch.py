"""The model server for bulk work: started when an evaluation needs it, stopped by whoever started it."""
from __future__ import annotations

import logging
import subprocess

import requests

from .config import ROOT, Config

log = logging.getLogger("aec")
_started: list[Config] = []


def reachable(cfg: Config) -> bool:
    try:
        return requests.get(cfg.for_batch().at("llm.base_url").rstrip("/") + "/models", timeout=3).ok
    except requests.RequestException:
        return False


def ensure(cfg: Config) -> None:
    s = cfg["batch"]["server"]
    if not s["auto"] or reachable(cfg):
        return
    log.info("starting the batch model server; this takes a few minutes")
    _started.append(cfg)
    r = subprocess.run([str(ROOT / s["script"]), "start"], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("the batch model server did not start: " + (r.stdout + r.stderr)[-400:])
    log.info("batch model server is ready")


def stop_started() -> None:
    """Stops the server only if this process started it."""
    while _started:
        subprocess.run([str(ROOT / _started.pop()["batch"]["server"]["script"]), "stop"], cwd=ROOT, stdin=subprocess.DEVNULL)
