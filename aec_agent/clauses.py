"""Clause structure of Korean standards and statutes: headings, references, limits."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,4})\.?\s+([^\d\s|].{0,58})$")
ARTICLE = re.compile(r"^제(\d+조(?:의\d+)?)\s*\(([^)]{1,60})\)")
CODE_REF = re.compile(r"(K[DC]S)\s?(\d\d)\s?(\d\d)\s?(\d\d)(?:\s?\((\d+(?:\.\d+)+)\))?")
LOCAL_NUM = re.compile(r"(?<![\d.\w-])(\d{1,2}(?:\.\d{1,2}){1,4})(?:\s?(?:항|절))?\s?(?:에서|에|을|를|의)?\s?(?:따[르라른]|참조|준[하용]|규정|정[한하])")
LOCAL_ART = re.compile(r"(?<![」\w])(?<!법 )(?<!령 )(?<!규칙 )(제\d+조(?:의\d+)?)")
OTHER_LAW = re.compile(r"」\s*(?:제\d+조(?:의\d+)?(?:제\d+항)?(?:제\d+호)?(?:\s*(?:및|부터|까지|또는|[,ㆍ·~])\s*)?)+")
LAW_REF = re.compile(r"「([^」]{2,60})」")
LIMIT = re.compile(r"(?<![\d.\w])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?"
                   r"(km/h|m/s|N/㎟|N/mm2|MPa|kPa|kN|mm|㎜|cm|㎝|km|m²|㎡|m|%|퍼센트|미터|센티미터|밀리미터|℃|°C|일|시간|회|배|년)"
                   r"\s?(이상|이하|이내|미만|초과)")


@dataclass
class Clause:
    no: str
    title: str
    path: list[str] = field(default_factory=list)      # headings above, outermost first
    blocks: list[str] = field(default_factory=list)


def _heading(block: str, statute: bool = False):
    if "\n" in block or " | " in block:
        return None
    if m := ARTICLE.match(block):
        return "제" + m[1], m[2], True          # an article carries its text on the same line
    if statute:                                # "1. ..." is an item of the article there
        return None
    m = NUMBERED.match(block)
    if m and not re.search(r"(다|음|함|것)\.?$|[:;,]$", m[2]):
        return m[1], m[2].strip(), False
    return None


def split_clauses(blocks: list[str]) -> list[Clause]:
    """Group blocks under their nearest heading. Front matter before clause 1 is dropped."""
    out: list[Clause] = []
    trail: dict[int, str] = {}
    # A guideline may quote an article or two; the numbering used most decides.
    articles = sum(bool(ARTICLE.match(b)) for b in blocks)
    statute = articles > sum(bool((h := _heading(b)) and "." in h[0]) for b in blocks)
    first = ("1", "1.1", "제1조")
    started = not any((h := _heading(b, statute)) and h[0] in first for b in blocks)
    for b in blocks:
        h = _heading(b, statute)
        if h and not started:
            started = h[0] in first
        if not started:
            continue
        if h:
            no, title, inline = h
            depth = 0 if inline else no.count(".")
            trail = {d: t for d, t in trail.items() if d < depth}
            out.append(Clause(no, title, [trail[d] for d in sorted(trail)], [b] if inline else []))
            trail[depth] = f"{no} {title}"
        elif out:
            out[-1].blocks.append(b)
        else:
            out.append(Clause("", "", [], [b]))
    return [c for c in out if any(x.strip() and x.strip() != "내용 없음" for x in c.blocks)]


def pack(blocks: list[str], limit: int) -> list[str]:
    """Join blocks up to `limit` characters; a longer block is cut at line or sentence ends."""
    parts = []
    for b in blocks:
        while len(b) > limit:
            cut = max(b.rfind("\n", 0, limit), b.rfind("다. ", 0, limit) + 2)
            cut = cut if cut > limit // 3 else limit
            parts.append(b[:cut].strip())
            b = b[cut:].strip()
        if b:
            parts.append(b)
    out, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) + 1 > limit:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{p}" if cur else p
    return out + ([cur] if cur else [])


def references(text: str, is_law: bool) -> list[dict]:
    """What a clause points to: standard codes, clauses of its own document, statutes."""
    refs, spans = [], []
    for m in CODE_REF.finditer(text):
        refs.append({"kind": "code", "code": f"{m[1]} {m[2]} {m[3]} {m[4]}", "clause": m[5] or ""})
        spans.append(m.span())
    rest = "".join(" " if any(a <= i < b for a, b in spans) else ch for i, ch in enumerate(text))
    refs += [{"kind": "law", "title": m[1]} for m in LAW_REF.finditer(rest)]
    rest = OTHER_LAW.sub("」 ", rest)           # an article right after 「…」 belongs to that statute
    pat = LOCAL_ART if is_law else LOCAL_NUM
    refs += [{"kind": "local", "clause": m[1]} for m in pat.finditer(rest)]
    seen, uniq = set(), []
    for r in refs:
        k = tuple(sorted(r.items()))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def limits(text: str) -> list[dict]:
    """Every 'value unit qualifier' statement with the sentence that carries it."""
    out = []
    for m in LIMIT.finditer(text):
        a = max(text.rfind("\n", 0, m.start()), text.rfind("다. ", 0, m.start()) + 1) + 1
        ends = [e for e in (text.find("\n", m.end()), text.find("다.", m.end()) + 2) if e > m.end()]
        out.append({"value": float(m[1].replace(",", "")), "unit": m[2], "qualifier": m[3],
                    "sentence": text[a:min(ends) if ends else len(text)].strip()[:300]})
    return out
