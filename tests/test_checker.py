"""Expected values are written by hand from the statute, not computed by the code under test."""
import pytest

from aec_agent.checker import RuleChecker, convert

CASES = [
    # property, value, unit, facts, verdict
    ("curve_radius", 280, "m", {"design_speed": 80, "max_superelevation": 6}, "적합"),
    ("curve_radius", 279, "m", {"design_speed": 80, "max_superelevation": 6}, "부적합"),
    ("curve_radius", 250, "m", {"design_speed": 80}, "판단 불가"),
    ("curve_radius", 300, "m", {"design_speed": 80}, "적합"),            # passes under any superelevation
    ("curve_radius", 200, "m", {"design_speed": 80}, "부적합"),          # fails under any superelevation
    ("grade", 4, "%", {"design_speed": 80, "road_class": "주간선도로", "terrain": "평지"}, "적합"),
    ("grade", 5, "%", {"design_speed": 80, "road_class": "주간선도로", "terrain": "평지"}, "조건부 적합"),
    ("grade", 5.1, "%", {"design_speed": 80, "road_class": "주간선도로", "terrain": "평지"}, "부적합"),
    ("grade", 7, "%", {"design_speed": 80, "road_class": "주간선도로", "terrain": "구릉지"}, "적합"),
    ("grade", 6, "%", {"design_speed": 80, "road_class": "고속국도", "terrain": "산지"}, "적합"),
    ("lane_width", 325, "cm", {"design_speed": 80, "area": "도시지역"}, "적합"),
    ("lane_width", 3.25, "m", {"design_speed": 100, "area": "도시지역"}, "조건부 적합"),
    ("lane_width", 3.25, "m", {"design_speed": 79, "area": "지방지역"}, "적합"),    # 70 or more, under 80
    ("right_shoulder_width", 2.0, "m", {"design_speed": 80, "area": "지방지역"}, "적합"),
    ("curve_length", 112.5, "m", {"design_speed": 80, "intersection_angle": 4}, "적합"),   # 450 / 4
    ("curve_length", 112, "m", {"design_speed": 80, "intersection_angle": 4}, "부적합"),
    ("cross_slope", 2.0, "%", {"pavement": "아스팔트콘크리트 포장"}, "적합"),
    ("cross_slope", 1.4, "%", {"pavement": "아스팔트콘크리트 포장"}, "부적합"),
    ("superelevation", 7, "%", {"area": "지방지역", "snowy": True}, "부적합"),
    ("superelevation", 7, "%", {"area": "지방지역", "snowy": False}, "적합"),
    ("stopping_sight", 120, "m", {"design_speed": 80}, "적합"),
    ("stopping_sight", 120, "m", {"design_speed": 85}, "판단 불가"),       # no such row
    ("sidewalk_width", 1.5, "m", {}, "조건부 적합"),
    ("vertical_clearance", 4.5, "m", {}, "적합"),
    ("deceleration_length", 155, "m", {"design_speed": 120, "ramp_speed": 60}, "적합"),
    ("lane_width", 3.5, "MPa", {"design_speed": 80}, "판단 불가"),
]


@pytest.mark.parametrize("prop,value,unit,facts,want", CASES)
def test_verdict(onto, prop, value, unit, facts, want):
    assert RuleChecker(onto).check(prop, value, unit, facts).verdict == want


def test_missing_fact_is_named(onto):
    v = RuleChecker(onto).check("curve_radius", 250, "m", {"design_speed": 80})
    assert v.missing == ["max_superelevation"]


def test_convert():
    assert convert(325, "cm", "m") == pytest.approx(3.25)
    with pytest.raises(ValueError):
        convert(1, "MPa", "m")
