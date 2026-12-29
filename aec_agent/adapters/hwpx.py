"""Minimal HWPX writer: the lossless way to hand text and tables to the generator."""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
SEC = "http://www.hancom.co.kr/hwpml/2011/section"


def _p(text: str) -> str:
    clean = "".join(ch for ch in text if ch >= " " or ch in "\t\n")
    return f"<hp:p><hp:run><hp:t>{escape(clean)}</hp:t></hp:run></hp:p>"


def _tbl(rows) -> str:
    body = "".join("<hp:tr>" + "".join(f"<hp:tc>{_p(str(c))}</hp:tc>" for c in r) + "</hp:tr>"
                   for r in rows)
    return f"<hp:p><hp:run><hp:tbl>{body}</hp:tbl></hp:run></hp:p>"


def write_hwpx(path: Path, blocks: list) -> None:
    body = "".join(_p(b) if isinstance(b, str) else _tbl(b) for b in blocks)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="{SEC}" xmlns:hp="{NS}">{body}</hs:sec>'
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/hwp+zip", zipfile.ZIP_STORED)
        z.writestr("Contents/section0.xml", xml)
