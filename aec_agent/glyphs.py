"""Readable text from equation fonts.

Hangul word processors draw equations with private codes that only their own
font can show. `clean` maps them to ordinary characters. `page_text` also
rebuilds fractions and indices on PDF pages, where positions are known.
"""
from __future__ import annotations

import re
import statistics

from .config import load_data

PRIVATE = re.compile("[-\U000f0000-\U0010ffff]")
BAR = ""
UNKNOWN = "□"


def _table() -> dict[str, str]:
    d = load_data("config/glyphs.json")
    out = {chr(int(k, 16)): v for k, v in d["single"].items()}
    for start, chars in d["runs"].items():
        out.update({chr(int(start, 16) + i): c for i, c in enumerate(chars)})
    return out


TABLE = _table()


def clean(text: str) -> str:
    return PRIVATE.sub(lambda m: TABLE.get(m[0], UNKNOWN), text) if text else text


def clean_all(x):
    """`clean` over every string in a JSON value."""
    if isinstance(x, str):
        return clean(x)
    if isinstance(x, list):
        return [clean_all(v) for v in x]
    return {k: clean_all(v) for k, v in x.items()} if isinstance(x, dict) else x


# ------------------------------------------------------------------ layout
def _tokens(page) -> list[dict]:
    return [{"x0": c["bbox"][0], "x1": c["bbox"][2], "y": c["origin"][1], "size": s["size"], "t": c["c"]}
            for b in page.get_text("rawdict")["blocks"] for l in b.get("lines", []) if abs(l["dir"][1]) < .1
            for s in l["spans"] for c in s["chars"]]


def _group(text: str, below: bool = False) -> str:
    """Parentheses where a fraction written on one line would be misread."""
    many = re.search(r"[\s+\-−=＋－·․/×]", text) or below and not re.fullmatch(r"[\d.,]+|[^\W\d]?(?:[_^]\w+)*", text)
    return f"({text})" if many and not re.fullmatch(r"\([^()]*\)", text) else text


def _fractions(tokens: list[dict]) -> list[dict]:
    """Replace each fraction bar, narrowest first, with '(above)/(below)' on the main line."""
    for bar in sorted((t for t in tokens if t["t"] == BAR), key=lambda t: t["x1"] - t["x0"]):
        inside = [t for t in tokens if t is not bar and t["t"] != BAR and bar["x0"] - 1 <= (t["x0"] + t["x1"]) / 2 <= bar["x1"] + 1]
        near = [t["size"] for t in inside if abs(t["y"] - bar["y"]) < 24]
        em = statistics.median(near) if near else 10
        # A nested fraction sits further off than plain text does; the next line of the page must stay out.
        above = [t for t in inside if (-2.4 if t.get("fraction") else -1.5) * em < t["y"] - bar["y"] < -.65 * em]
        below = [t for t in inside if 0 < t["y"] - bar["y"] < (1.9 if t.get("fraction") else .8) * em]
        if not above or not below:
            bar["t"] = "/" if above or below else ""
            continue
        text = "/".join(_group(_lines(side).replace("\n", " "), side is below) for side in (above, below))
        used = {id(t) for t in (*above, *below, bar)}
        tokens = [t for t in tokens if id(t) not in used]
        tokens.append({"x0": bar["x0"], "x1": bar["x1"], "y": bar["y"] - .36 * em, "size": em, "t": text, "fraction": True})
    return tokens


def _lines(tokens: list[dict]) -> str:
    """Tokens in reading order. Small characters beside a larger one become ^ or _ indices."""
    if not tokens:
        return ""
    main = statistics.median(t["size"] for t in tokens)
    main = max(main, max(t["size"] for t in tokens if t["t"].strip() or len(tokens) == 1) * .85) if len(tokens) < 12 else main
    rows: list[dict] = []
    for t in sorted((t for t in tokens if t["size"] >= .8 * main), key=lambda t: t["y"]):
        if rows and t["y"] - rows[-1]["y"] < 3.2:
            rows[-1]["items"].append(t)
        else:
            rows.append({"y": t["y"], "items": [t]})
    loose = []
    for t in sorted((t for t in tokens if t["size"] < .8 * main), key=lambda t: t["x0"]):
        host = min(((abs(t["y"] - r["y"]), n) for n, r in enumerate(rows) if -8 < t["y"] - r["y"] < 5.5
                    and any(-2.5 < t["x0"] - i["x1"] < 3 for i in r["items"])), default=None)
        if host:
            rows[host[1]]["items"].append({**t, "index": True})
        else:
            loose.append(t)
    for t in sorted(loose, key=lambda t: t["y"]):
        row = next((r for r in rows if abs(r["y"] - t["y"]) < 3.2), None)
        if row:
            row["items"].append(t)
        else:
            rows.append({"y": t["y"], "items": [t]})
    out = []
    for r in sorted(rows, key=lambda r: r["y"]):
        text, end, mode = "", None, ""
        for t in sorted(r["items"], key=lambda t: t["x0"]):
            shift = t["y"] - r["y"] if t.get("index") else 0
            now = "^" if shift < -1.5 else "_" if shift > .8 else ""
            if end is not None and t["x0"] - end > .28 * t["size"] and not text.endswith(" "):
                text += " "
            text += (now if now and now != mode and t["t"].strip() else "") + clean(t["t"])
            end, mode = t["x1"], now if t["t"].strip() or not now else mode
        if text.strip():
            out.append(re.sub(r"[ \t]+", " ", text).strip())
    return "\n".join(out)


def page_text(page) -> str:
    """Text of a PDF page. Pages without equations go through the library unchanged."""
    text = page.get_text("text", sort=True)
    if BAR not in text and not any("" <= c <= "" for c in text):
        return clean(text)
    return _lines(_fractions(_tokens(page)))
