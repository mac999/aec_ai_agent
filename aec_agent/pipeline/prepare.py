"""Raw downloads -> one clean HWPX or PDF per document, plus a catalogue.

The catalogue keeps the newest edition of each standard code as current and
records what it replaced.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

from ..adapters.hwp import read_hwp
from ..adapters.hwpx import write_hwpx
from ..collectors import safe_name
from ..ontology import Ontology
from . import STAGES, Stage, log

CODE = re.compile(r"(K[DC]S)[ _]?(\d\d)[ _]?(\d\d)[ _]?(\d\d)")
MAX_MEMBER = 200 << 20


def unzip(path: Path, out: Path):
    """Extract documents flat, so an archive path can never leave `out`."""
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            name = i.filename
            if not i.flag_bits & 0x800:          # legacy archives store cp949 names
                name = name.encode("cp437", "replace").decode("cp949", "replace")
            if i.is_dir() or not name.lower().endswith((".hwp", ".hwpx", ".pdf")):
                continue
            if i.file_size > MAX_MEMBER:
                raise ValueError(f"{name}: too large")
            dest = out / safe_name(name)
            out.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(i))
            yield dest


def clean_title(name: str) -> tuple[str, str]:
    """(title, standard code) from a file name full of revision labels."""
    s = Path(name).stem.replace("_", " ").replace("+", " ")
    s = re.sub(r"[(（][^()（）]*(전문|개정|최종|안|수정|2[56]\.\s?\d*)[^()（）]*[)）]", " ", s)
    m = CODE.search(s)
    code = f"{m[1]} {m[2]} {m[3]} {m[4]}" if m else ""
    if m:
        s = f"{code} {s[m.end():]}"
    s = re.sub(r"개정\s*전문|개정안|전문$|^\d{6,8}|^\d+\.\s*", " ", s)
    s = re.sub(r"\((최종|\d)\)|\s\.|\)$(?<!\(.\))", " ", s) if "(" not in s else re.sub(r"\((최종|\d)\)", " ", s)
    return re.sub(r"\s+", " ", s).strip(" ._"), code


def law_blocks(text: str, onto: Ontology) -> list:
    blocks = []
    for line in text.split("\n"):
        m = re.fullmatch(r"\[\[table_(\d+)\]\]", line.strip())
        if not m:
            if line.strip():
                blocks.append(line.strip())
        elif rows := onto.table_rows(int(m[1])):
            blocks.append(rows)
        else:
            blocks.append(f"[표 {int(m[1])}: 원문 그림 참조]")
    return blocks


@STAGES.register("prepare")
class Prepare(Stage):
    needs = ("collect",)
    files = ("config/ontology/*.json", "aec_agent/pipeline/prepare.py", "aec_agent/adapters/hwp*.py")

    def outputs(self):
        return [self.cfg.path("docs") / "catalog.json"]

    def run(self):
        raw, docs = self.cfg.path("raw"), self.cfg.path("docs")
        onto = Ontology(self.cfg["ontology"])
        shutil.rmtree(docs, ignore_errors=True)
        collected = json.loads((raw / "collected.json").read_text(encoding="utf-8"))["files"]
        entries, failed = [], []
        for rec in collected:
            src = raw / rec["source"] / rec["file"]
            if src.suffix == ".zip":
                members = list(unzip(src, src.parent / "unpacked"))
            elif src.suffix in (".hwp", ".hwpx", ".pdf", ".txt"):
                members = [src]
            else:
                continue
            for m in members:
                if re.search(r"신구(조문|대[조비])", m.name):      # side-by-side tables repeat both texts
                    continue
                title, code = clean_title(rec.get("rename") or m.name)
                entries.append({"title": title, "code": code, "category": rec["category"],
                                "source": rec["source"], "source_title": rec["source_title"],
                                "url": rec["url"], "published": rec.get("published") or "", "caution": rec.get("caution", ""),
                                "raw": str(m.relative_to(raw))})
        newest: dict[str, dict] = {}
        for e in sorted(entries, key=lambda e: e["published"]):
            key = e["code"] or e["title"]
            if key in newest:
                e["replaces"] = [*newest[key].get("replaces", []),
                                 {k: newest[key][k] for k in ("title", "published", "url")}]
            newest[key] = e
        catalog = []
        for e in newest.values():
            src = raw / e["raw"]
            dest = docs / e["category"] / (safe_name(e["title"]) + (".pdf" if src.suffix == ".pdf" else ".hwpx"))
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                if src.suffix in (".hwp", ".txt"):
                    blocks = read_hwp(src) if src.suffix == ".hwp" else law_blocks(src.read_text(encoding="utf-8"), onto)
                    write_hwpx(dest, blocks)
                    content = json.dumps(blocks, ensure_ascii=False).encode()
                else:
                    shutil.copyfile(src, dest)
                    content = src.read_bytes()
            except Exception as exc:
                log.warning("cannot convert %s: %s", src.name, exc)
                failed.append(src.name)
                continue
            catalog.append({**e, "doc_id": f"{e['category']}/{dest.stem}", "file": str(dest.relative_to(docs)),
                            "sha256": hashlib.sha256(content).hexdigest()})
        catalog.sort(key=lambda e: e["doc_id"])
        self.outputs()[0].write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"documents": len(catalog), "superseded": len(entries) - len(newest), "failed": failed}
