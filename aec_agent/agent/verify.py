"""Checks on a finished answer: citations resolve, numbers have a source."""
import re

CITE = re.compile(r"\[(S\d+)\]")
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


def quote_supports(quote: str, limit: float, text: str) -> bool:
    """The quote is verbatim in the passage and carries the limit."""
    flat = re.sub(r"\s+", "", quote)
    return len(flat) >= 6 and flat in re.sub(r"\s+", "", text) and norm_num(str(limit)) in {norm_num(n) for n in NUMBER.findall(quote)}
