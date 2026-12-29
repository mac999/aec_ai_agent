"""Legacy .hwp -> text and table blocks, through pyhwp.

A block is a str (paragraph) or a list of rows (table).
"""
from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET


def _paragraph(p) -> list:
    text, nested = [], []

    def walk(e):
        for c in e:
            if c.tag == "Text":
                text.append(c.text or "")
            elif c.tag == "ControlChar" and c.get("name") == "TAB":
                text.append(" ")
            elif c.tag == "TableControl":
                nested.append(_table(c))
            elif c.tag == "Paragraph":
                nested.extend(_paragraph(c))
            elif c.tag not in ("Header", "Footer"):
                walk(c)

    walk(p)
    s = "".join(text).strip()
    return ([s] if s else []) + [n for n in nested if n]


def _flat(block) -> str:
    return block if isinstance(block, str) else " ".join(" ".join(r) for r in block)


def _table(t) -> list[list[str]]:
    rows = []
    for tr in t.iter("TableRow"):
        cells = [" ".join(_flat(b) for p in tc.findall("Paragraph") + tc.findall("*/Paragraph")
                          for b in _paragraph(p)).strip() for tc in tr.findall("TableCell")]
        if any(cells):
            rows.append(cells)
    return rows


def read_hwp(path: Path) -> list:
    from hwp5.xmlmodel import Hwp5File
    logging.getLogger("hwp5").setLevel(logging.ERROR)
    with tempfile.TemporaryFile() as f:
        Hwp5File(str(path)).xmlevents().dump(f)
        f.seek(0)
        root = ET.parse(io.BytesIO(f.read())).getroot()
    blocks = []

    def walk(e):
        for c in e:
            if c.tag == "Paragraph":
                blocks.extend(_paragraph(c))
            else:
                walk(c)

    body = root.find("BodyText")
    walk(root if body is None else body)
    return blocks
