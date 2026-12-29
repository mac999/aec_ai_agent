"""Passages for a text search engine: current editions, with citation fields."""
from ..config import read_jsonl, write_jsonl
from . import EXPORTERS, Exporter

FIELDS = ("id", "title", "code", "clause", "clause_title", "path", "text", "category", "published", "url", "caution", "origin",
          "source_id", "page_numbers", "provenance")


@EXPORTERS.register("rag")
class Rag(Exporter):
    def export(self):
        rows = [r for r in read_jsonl(self.out / "corpus" / "chunks.jsonl") if r["current"]]
        return {"passages": write_jsonl(self.dir / "passages.jsonl", ({k: r[k] for k in FIELDS} for r in rows))}
