"""Document sources. Add one by registering a Collector and listing it in sources.json."""
from __future__ import annotations

import hashlib
import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

import requests

from ..registry import Registry

COLLECTORS = Registry("collector", __name__)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) aec-ai-agent"}


def safe_name(name: str) -> str:
    """A bare file name: no directories, no control characters."""
    name = re.sub(r"[\x00-\x1f<>:\"|?*]", "_", name.replace("\\", "/").rsplit("/", 1)[-1])
    return name.strip(". ") or "file"


class Collector(ABC):
    HOST = ""                          # documents collected here have this in their address

    @staticmethod
    def locate(url: str, title: str, clause: str) -> tuple[str, bool]:
        """(address of a clause, whether it opens at that clause)."""
        return url, False

    def __init__(self, spec: dict, raw_dir: Path):
        self.spec, self.dir = spec, raw_dir / spec["id"]
        self.http = requests.Session()
        self.http.headers.update(UA)

    @abstractmethod
    def fetch(self) -> list[dict]:
        """Save files under self.dir and return one record per file."""

    def save(self, name: str, data: bytes, url: str, **meta) -> dict:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / safe_name(name)
        path.write_bytes(data)
        return {"source": self.spec["id"], "file": path.name, "url": url,
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **meta}

    def run(self, force: bool = False) -> list[dict]:
        manifest = self.dir / "manifest.json"
        if manifest.exists() and not force:
            return json.loads(manifest.read_text(encoding="utf-8"))
        recs = self.fetch()
        if not recs:
            raise RuntimeError(f"{self.spec['id']}: nothing collected")
        manifest.write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
        return recs


def locate(url: str, title: str, clause: str) -> tuple[str, bool]:
    owner = next((c for c in COLLECTORS.classes() if c.HOST and c.HOST in url), Collector)
    return owner.locate(url, title, clause)
