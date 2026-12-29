import re

import pytest

from aec_agent.glyphs import PRIVATE, clean, clean_all, page_text


def test_codes_become_characters():
    assert clean(" =  MPa") == "fck = 21 MPa"
    assert clean(", 10") == "θ/2, 10−6"
    assert clean_all({"a": ["", 3, None]}) == {"a": ["0.3", 3, None]}
    assert clean("보통 글 A²") == "보통 글 A²" and clean("") == "□"


@pytest.fixture(scope="module")
def commentary(cfg):
    import pymupdf
    path = next(cfg.path("docs").rglob("*해설*.pdf"), None)
    if not path:
        pytest.skip("documents not collected")
    with pymupdf.open(path) as pdf:
        yield pdf


def test_fractions_and_indices_are_rebuilt(commentary):
    p = page_text(commentary[362])
    for want in ("tan(θ/2)", "sin(θ/2)", "sec(θ/2)", "1/R＝C․L", "A ^2"):
        assert want in p, want
    assert "100^2/360=27.78" in page_text(commentary[349])


def test_no_text_is_lost(commentary):
    for n in (133, 299, 304, 349, 362):
        raw = clean(commentary[n].get_text())
        assert not PRIVATE.search(page_text(commentary[n]))
        a, b = (sorted(re.sub(r"[\s^_()/]", "", t)) for t in (raw, page_text(commentary[n])))
        assert abs(len(a) - len(b)) <= 3


def test_plain_pages_are_untouched(commentary):
    page = next(p for p in commentary.pages(100, 130) if not PRIVATE.search(p.get_text()))
    assert page_text(page) == page.get_text("text", sort=True)
