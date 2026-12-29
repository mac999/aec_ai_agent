"""The documents themselves: source files, clauses, page pictures, and where a clause is published."""
from __future__ import annotations

import functools
import json
import re
import threading
from pathlib import Path

from ..adapters.tools import GeneratorTool
from ..clauses import split_clauses
from ..collectors import locate
from ..config import Config
from ..glyphs import clean
from . import NotFound


class Library:
    def __init__(self, cfg: Config, rows: list[dict]):
        self.cfg, self.rows, self.root = cfg, rows, cfg.path("docs").resolve()
        self.by_id = {r["id"]: r for r in rows}
        keep = cfg["web"]["cache"]
        path = self.root / "catalog.json"
        self.files = {e["doc_id"]: e["file"] for e in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}
        self.by_doc: dict[str, list[dict]] = {}
        for r in rows:
            self.by_doc.setdefault(r["doc_id"], []).append(r)
        self.sections = functools.lru_cache(keep["documents"])(self._sections)
        self.page_image = functools.lru_cache(keep["pages"])(self._page_image)
        self.lock = threading.Lock()          # the PDF library is not thread safe

    def file(self, doc_id: str) -> Path | None:
        name = self.files.get(doc_id)
        path = (self.root / name).resolve() if name else None
        return path if path and path.is_file() and path.is_relative_to(self.root) else None

    def published(self, chunk: dict) -> tuple[str, bool]:
        """(publisher's address, whether it opens at the clause)."""
        return locate(chunk["url"], chunk["title"], chunk["clause"]) if chunk.get("url") else ("", False)

    def passage(self, doc_id: str, chunk_id: str = "") -> dict:
        """The passage asked for, or the first one of the document."""
        rows = self.by_doc.get(doc_id)
        if not rows:
            raise NotFound(doc_id)
        return next((r for r in rows if r["id"] == chunk_id), rows[0])

    @staticmethod
    def page_number(chunk: dict) -> int:
        m = re.fullmatch(r"p\.(\d+)", chunk["clause"])
        return int(m[1]) if m else 1

    def page_count(self, doc_id: str) -> int:
        """0 unless the source is a PDF."""
        import pymupdf
        path = self.file(doc_id)
        if not path or path.suffix != ".pdf":
            return 0
        with self.lock, pymupdf.open(path) as pdf:
            return len(pdf)

    def _page_image(self, doc_id: str, number: int) -> bytes:
        import pymupdf
        if not 1 <= number <= self.page_count(doc_id):
            raise NotFound(f"{doc_id} p.{number}")
        with self.lock, pymupdf.open(self.file(doc_id)) as pdf:
            return pdf[number - 1].get_pixmap(dpi=self.cfg["web"]["document"]["page_dpi"]).tobytes("png")

    def _sections(self, doc_id: str) -> list[dict]:
        """The whole document by clause. Without a source file, the stored passages in order."""
        if doc_id not in self.by_doc:
            raise NotFound(doc_id)
        path = self.file(doc_id)
        if path and path.suffix == ".hwpx":
            found = split_clauses([clean(b) for b in GeneratorTool(self.cfg).read_hwpx(path)])
            return [{"no": c.no, "title": c.title, "text": "\n".join(c.blocks)} for c in found]
        return [{"no": r["clause"], "title": r["clause_title"], "text": r["text"], "id": r["id"]} for r in self.by_doc[doc_id]]
