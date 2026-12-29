"""One searchable corpus: collected documents cut by clause, plus existing v0.5.4 text."""
from __future__ import annotations

import hashlib
import json
import re

from ..adapters.tools import GeneratorTool
from ..clauses import CODE_REF, pack, split_clauses
from ..config import read_jsonl, write_jsonl
from ..glyphs import clean, page_text
from . import STAGES, Stage, log


# Where a passage came from, under the names gen_aec_syn_data uses. Its `id` is kept
# as `source_id`: `id` is this corpus's own key, and the tool repeats ids across runs.
SOURCE_FIELDS = ("source_id", "page_numbers", "provenance")
# DAPT rows have no provenance object. Their page_range is not turned into page_numbers:
# for many documents it holds the page count.
DAPT_SOURCE = ("source_type", "source_name", "source_org", "source_date", "section_path", "page_range", "license")


def source_of(r: dict) -> dict:
    """Source fields of a rag_corpus or dapt row, values as the tool wrote them."""
    return {"source_id": r["id"], "page_numbers": r.get("page_numbers") or [],
            "provenance": r["provenance"] if "provenance" in r else {k: r[k] for k in DAPT_SOURCE if k in r}}


def chunk_id(*parts) -> str:
    return hashlib.sha1("\x1f".join(map(str, parts)).encode()).hexdigest()[:14]


@STAGES.register("corpus")
class Corpus(Stage):
    needs = ("prepare",)
    settings = ("corpus",)
    files = ("aec_agent/clauses.py", "aec_agent/pipeline/corpus.py", "aec_agent/glyphs.py", "config/glyphs.json")

    def outputs(self):
        return [self.out / "corpus" / "chunks.jsonl", self.out / "corpus" / "documents.json"]

    def _blocks(self, entry) -> list[str]:
        path = self.cfg.path("docs") / entry["file"]
        if path.suffix == ".hwpx":
            return list(map(clean, self.tool.read_hwpx(path)))
        import pymupdf
        blocks = []
        with pymupdf.open(path) as pdf:
            for n, page in enumerate(pdf, 1):
                text = re.sub(r"[ \t]+", " ", page_text(page)).strip()
                if text and text.count("····") < 5:        # skip contents pages
                    blocks.append(f"[p.{n}]\n{text}")
        return blocks

    def _collected(self):
        c = self.cfg["corpus"]
        for e in json.loads((self.cfg.path("docs") / "catalog.json").read_text(encoding="utf-8")):
            blocks = self._blocks(e)
            doc = {"doc_id": e["doc_id"], "title": e["title"], "code": e["code"], "category": e["category"],
                   "url": e["url"], "published": e["published"], "caution": e.get("caution", ""),
                   "origin": "collected", "current": True, "replaces": e.get("replaces", []), "superseded_by": ""}
            chunks, name = [], e["file"].rsplit("/", 1)[-1]
            if e["file"].endswith(".pdf"):
                groups = [(re.match(r"\[(p\.\d+)\]", b)[1], "", [], pack([b.split("\n", 1)[1]], c["max_chars"])) for b in blocks]
            else:
                groups = [(k.no, k.title, k.path, pack(k.blocks, c["max_chars"])) for k in split_clauses(blocks)]
            for no, title, path, texts in groups:
                for i, t in enumerate(texts):
                    if len(t) >= c["min_chars"] or no.startswith("제"):
                        chunks.append({"clause": no, "clause_title": title, "path": path, "part": i, "text": t,
                                       "source_id": "", "page_numbers": [int(no[2:])] if no.startswith("p.") else [],
                                       "provenance": {"source_name": name}})
            total = sum(map(len, blocks))
            doc["coverage"] = round(sum(len(c["text"]) for c in chunks) / total, 3) if total else 0
            if doc["coverage"] < c["min_coverage"]:
                log.warning("%s: only %.0f%% of the text was indexed", doc["title"], doc["coverage"] * 100)
            yield doc, chunks

    def _existing(self, codes: set[str]):
        c = self.cfg["corpus"]["v054"]
        root, want, skip = self.cfg.path("v054"), re.compile(c["title_pattern"]), re.compile(c["title_exclude"])
        for folder in sorted({p.parent for n in ("rag_corpus.jsonl", "dapt_training_data.jsonl") for p in root.rglob(n)}):
            cat, title = folder.relative_to(root).parts[0], folder.name
            if cat.startswith("50_") or not (cat in c["categories"] or (want.search(title) and not skip.search(title))):
                continue
            rows = [r for n in ("rag_corpus.jsonl", "dapt_training_data.jsonl") if (folder / n).exists()
                    for r in read_jsonl(folder / n)]
            if not rows:
                continue
            m = CODE_REF.search(title.replace("_", " "))
            code = f"{m[1]} {m[2]} {m[3]} {m[4]}" if m and not m[4] + m[3] == "0000" else ""
            by = next((v for k, v in (c.get("superseded") or {}).items() if k in title), "")
            if code in codes:
                by = code
            prov = rows[0].get("provenance") or {}
            doc = {"doc_id": f"v054/{cat}/{title}", "title": title, "code": code, "category": cat, "url": "",
                   "published": str(prov.get("effective_date") or rows[0].get("source_date") or ""), "caution": "",
                   "origin": "v054", "current": not by, "replaces": [], "superseded_by": by}
            yield doc, [{"clause": "", "clause_title": "", "path": [], "part": i, "text": clean(r["text"]), **source_of(r)}
                        for i, r in enumerate(rows)]

    def run(self):
        self.tool = GeneratorTool(self.cfg)
        docs, rows, seen = [], [], set()
        collected = list(self._collected())
        codes = {d["code"] for d, _ in collected if d["code"]}
        for doc, chunks in [*collected, *self._existing(codes)]:
            n = 0
            for c in chunks:
                digest = (doc["doc_id"] if doc["origin"] == "collected" else "", hashlib.sha1(c["text"].encode()).digest())
                if digest in seen:
                    continue
                seen.add(digest)
                n += 1
                rows.append({"id": chunk_id(doc["doc_id"], c["clause"], c["part"], c["text"]), **c,
                             **{k: doc[k] for k in ("doc_id", "title", "code", "category", "url", "published",
                                                    "caution", "origin", "current")}})
            if n:
                docs.append({**doc, "chunks": n})
        write_jsonl(self.outputs()[0], rows)
        self.outputs()[1].write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
        low = sum(d.get("coverage", 1) < self.cfg.at("corpus.min_coverage") for d in docs)
        return {"documents": len(docs), "low_coverage": low, "chunks": len(rows), "current_chunks": sum(r["current"] for r in rows),
                "with_clause": sum(bool(r["clause"]) for r in rows)}
