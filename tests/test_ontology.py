"""The transcribed tables, cross-checked against an independent text source."""
import re

import pytest


def test_every_rule_has_a_clause_and_known_keys(onto):
    assert len(onto.requirements) > 300
    for r in onto.requirements:
        assert re.fullmatch(r"제\d+조", r.clause) and r.property in onto.properties
        assert set(r.when) <= set(onto.conditions)


def test_limits_move_one_way_with_speed(onto):
    """A higher design speed never relaxes a requirement."""
    series = {}
    for r in onto.requirements:
        s = r.when.get("design_speed")
        if s is not None and not isinstance(r.limit, tuple):
            rest = str({k: v for k, v in r.when.items() if k != "design_speed"})
            series.setdefault((r.id.split(":")[0], rest, r.op), []).append((s["min"] if isinstance(s, dict) else s, r.limit))
    for (name, _, op), pts in series.items():
        lims = [v for _, v in sorted(pts)]
        assert lims == sorted(lims, reverse=op == "<="), name


# Printed with a different layout there; compared by eye against the statute images.
LAID_OUT_SIDEWAYS = ("vertical_curve_k", "taper_length")


def test_tables_match_the_ministry_commentary(cfg, onto):
    pdf = next((cfg.path("raw") / "molit-17894").glob("*최종*해설.pdf"), None)
    if not pdf:
        pytest.skip("commentary not collected")
    import pymupdf
    with pymupdf.open(pdf) as d:            # the statute itself is reprinted at the front
        text = "\n".join(d[i].get_text("text", sort=True) for i in range(20, 60))
    lines = [[float(x) for x in re.findall(r"\d+(?:\.\d+)?", ln)] for ln in text.split("\n")]
    checked = 0
    for rule in onto.rules:
        if "rows" not in rule or rule.get("row_match") == "floor" or rule["row"] != "design_speed" or rule["id"] in LAID_OUT_SIDEWAYS:
            continue
        for speed, vals in rule["rows"].items():
            want = [float(v) for v in (vals if isinstance(vals, list) else [vals]) if v is not None]
            assert [float(speed), *want] in lines, (rule["id"], speed)
            checked += 1
    assert checked == 84
