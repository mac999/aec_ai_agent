"""A review written out as a file: the question, verdicts, answer and cited clauses, as DOCX or PDF.

Author, creator and producer fields are left empty.
"""
from __future__ import annotations

import html
import io
import re
from datetime import date

CITE = re.compile(r"\[(S\d+)\]")


def read_turn(raw, limits: dict) -> dict:
    """What the page sent, cut to size. Nothing is kept on the server."""
    raw = raw if isinstance(raw, dict) else {}
    text = lambda v, n: str(v or "")[:n]
    rows = [r for r in raw.get("verdicts") or [] if isinstance(r, dict)][:limits["report_rows"]]
    srcs = [s for s in raw.get("sources") or [] if isinstance(s, dict)][:limits["report_sources"]]
    return {"question": text(raw.get("question"), limits["question_chars"]),
            "answer": text(raw.get("answer"), limits["report_chars"]),
            "verdicts": [{k: text(r.get(k), 600) for k in ("item", "value", "verdict", "reason", "clause", "cite")} for r in rows],
            "sources": [{k: text(s.get(k), limits["report_chars"] if k == "text" else 300) for k in ("cite", "title", "clause", "clause_title", "text")} for s in srcs]}


def _cited(turn: dict) -> list[dict]:
    used = set(CITE.findall(turn["answer"])) | {r["cite"] for r in turn["verdicts"] if r["cite"]}
    return [s for s in turn["sources"] if s["cite"] in used] or turn["sources"][:3]


def to_docx(turn: dict, words: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt
    d = Document()
    p = d.core_properties
    p.author = p.last_modified_by = p.comments = p.keywords = p.category = ""
    p.title = turn["question"][:80]
    d.styles["Normal"].font.size = Pt(10)
    d.add_heading(words["title"], level=1)
    d.add_paragraph(f"{words['date']}: {date.today().isoformat()}")
    d.add_heading(words["question"], level=2)
    d.add_paragraph(turn["question"])
    if turn["verdicts"]:
        d.add_heading(words["verdicts"], level=2)
        t = d.add_table(rows=1, cols=4)
        t.style = "Table Grid"
        for c, h in zip(t.rows[0].cells, (words["item"], words["result"], words["reason"], words["clause"])):
            c.text = h
        for r in turn["verdicts"]:
            for c, v in zip(t.add_row().cells, (f"{r['item']} {r['value']}", r["verdict"], r["reason"], f"{r['clause']} {r['cite']}".strip())):
                c.text = v
    d.add_heading(words["answer"], level=2)
    for line in turn["answer"].split("\n"):
        if line.strip():
            d.add_paragraph(line.strip().replace("**", ""))
    d.add_heading(words["sources"], level=2)
    for s in _cited(turn):
        d.add_paragraph(f"[{s['cite']}] {s['title']} {s['clause']} {s['clause_title']}".strip()).runs[0].bold = True
        d.add_paragraph(s["text"])
    d.add_paragraph(words["note"]).runs[0].italic = True
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def to_pdf(turn: dict, words: dict) -> bytes:
    import pymupdf
    e = html.escape
    rows = "".join(f"<tr><td>{e(r['item'])} <b>{e(r['value'])}</b></td><td><b>{e(r['verdict'])}</b></td><td>{e(r['reason'])}</td>"
                   f"<td>{e(r['clause'])} {e(r['cite'])}</td></tr>" for r in turn["verdicts"])
    body = [f"<h1>{e(words['title'])}</h1><p class='dim'>{e(words['date'])}: {date.today().isoformat()}</p>",
            f"<h2>{e(words['question'])}</h2><p>{e(turn['question'])}</p>"]
    if rows:
        body.append(f"<h2>{e(words['verdicts'])}</h2><table><tr><th>{e(words['item'])}</th><th>{e(words['result'])}</th>"
                    f"<th>{e(words['reason'])}</th><th>{e(words['clause'])}</th></tr>{rows}</table>")
    body.append(f"<h2>{e(words['answer'])}</h2>" + "".join(f"<p>{e(x.strip().replace('**', ''))}</p>" for x in turn["answer"].split("\n") if x.strip()))
    body.append(f"<h2>{e(words['sources'])}</h2>" + "".join(
        f"<p><b>[{e(s['cite'])}] {e(s['title'])} {e(s['clause'])} {e(s['clause_title'])}</b></p><p class='src'>{e(s['text'])}</p>" for s in _cited(turn)))
    body.append(f"<p class='dim'><i>{e(words['note'])}</i></p>")
    css = ("@font-face {font-family: kr; src: url(kr.ttf);} * {font-family: kr; font-size: 10pt;} h1 {font-size: 16pt;} h2 {font-size: 12pt; margin-top: 10pt;}"
           " table {border-collapse: collapse; width: 100%;} td, th {border: 1px solid #999; padding: 3pt; vertical-align: top;}"
           " .dim {color: #555;} .src {color: #333; font-size: 9pt;}")
    archive = pymupdf.Archive()
    archive.add(pymupdf.Font("korea").buffer, "kr.ttf")
    story, out = pymupdf.Story(html="".join(body), user_css=css, archive=archive), io.BytesIO()
    writer, page = pymupdf.DocumentWriter(out), pymupdf.paper_rect("a4")
    more = True
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(page + (48, 48, -48, -48))
        story.draw(dev)
        writer.end_page()
    writer.close()
    doc = pymupdf.open(stream=out.getvalue(), filetype="pdf")
    doc.subset_fonts()                              # only the glyphs used, not the whole CJK font
    doc.set_metadata({})
    return doc.tobytes(garbage=3, deflate=True)


FORMATS = {"docx": (to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
           "pdf": (to_pdf, "application/pdf")}
