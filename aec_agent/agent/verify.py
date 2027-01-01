"""Checks on a finished answer: citations resolve, numbers have a source."""
import re

CITE = re.compile(r"\[(S\d+)\]")
QUALIFIERS = {"이상", "이하", "이내", "초과", "미만", "최소", "최대", "최소두께"}
NUMBER = re.compile(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?")


def norm_num(s: str) -> str:
    return f"{float(s.replace(',', '')):g}"


def verify(answer: str, sources: list[dict], known_text: str) -> dict:
    ids = {s["cite"] for s in sources}
    cited = list(dict.fromkeys(CITE.findall(answer)))
    body = re.sub(r"(?m)^[\s*#-]*\d+[.)]\s", "", CITE.sub("", answer))
    known = {norm_num(n) for n in NUMBER.findall(known_text)}
    loose = [n for n in dict.fromkeys(NUMBER.findall(body)) if norm_num(n) not in known]
    return {"cited": [c for c in cited if c in ids], "ghost": [c for c in cited if c not in ids],
            "unsupported_numbers": loose}


NEGATED = re.compile(r"(이상|초과)\s*(?:\S+\s*){0,2}?(?:[여어아]서는\s*안|금지)")
FLIP = {"이상": "미만", "초과": "이하"}


def states(qualifier: str, text: str) -> bool:
    """The qualifier is in the text, or "5mm 이상 발생하여서는 안" states 미만."""
    return qualifier in text or any(FLIP[m[1]] == qualifier for m in NEGATED.finditer(text))


def quote_supports(quote: str, limit: float, text: str) -> bool:
    """The quote is verbatim in the passage and carries the limit."""
    flat = re.sub(r"\s+", "", quote)
    return len(flat) >= 6 and flat in re.sub(r"\s+", "", text) and norm_num(str(limit)) in {norm_num(n) for n in NUMBER.findall(quote)}


def table_supports(quote: str, limit: float, text: str) -> bool:
    """A flattened table ("names | values"): the quote's pieces, split at "...", are in the passage,
    and one piece names a row whose values hold the limit."""
    want, flat = norm_num(str(limit)), re.sub(r"\s+", "", text)
    if want not in {norm_num(n) for n in NUMBER.findall(quote)}:
        return False
    rows = [line.split("|", 1) for line in text.split("\n") if " | " in line]
    found = False
    for piece in (p.strip() for p in re.split(r"\.{3}|…", quote)):
        words = [w for w in re.findall(r"[가-힣A-Za-z]{2,}", piece) if w not in QUALIFIERS]
        if not words:
            continue
        in_row = [r for r in rows if all(w in r[0] for w in words)]
        if not in_row and re.sub(r"\s+", "", piece) not in flat:
            return False
        found = found or any(want in {norm_num(n) for n in NUMBER.findall(r[1])} for r in in_row)
    return found
