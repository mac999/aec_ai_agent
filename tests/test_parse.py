import pytest

from aec_agent.agent.parse import QuestionParser


@pytest.fixture
def parse(onto, cfg):
    return QuestionParser(onto, cfg["profile"])


def test_design_values_and_facts(parse):
    p = parse.rules("설계속도 80km/h 주간선도로 평지 구간인데 곡선반지름 250m, 종단경사 6%로 설계했어")
    assert p.facts == {"road_class": "주간선도로", "terrain": "평지", "design_speed": 80}
    assert [(c["property"], c["value"], c["unit"]) for c in p.checks] == [("curve_radius", 250, "m"), ("grade", 6, "%")]


def test_superelevation_is_a_condition_beside_a_radius(parse):
    p = parse.rules("설계속도 80km/h, 편경사 6%, 평면곡선 반지름은 280m")
    assert p.facts["max_superelevation"] == 6 and [c["property"] for c in p.checks] == ["curve_radius"]
    assert [c["property"] for c in parse.rules("도시지역 최대 편경사 7%로 했다").checks] == ["superelevation"]


def test_asking_for_a_limit(parse):
    p = parse.rules("설계속도 60 도로의 정지시거 기준은?")
    assert p.asks == ["stopping_sight"] and p.facts["design_speed"] == 60 and not p.checks


def test_longer_alias_wins(parse):
    assert [c["property"] for c in parse.rules("교차로 종단경사 4%").checks] == ["intersection_grade"]


def test_model_cannot_add_numbers(parse):
    q = "숏크리트 압축강도 18MPa"
    got = {"facts": {"design_speed": 100, "terrain": "사막"}, "checks": [{"property": "grade", "value": 7, "unit": "%"}],
           "other": [{"item": "압축강도", "value": 18, "unit": "MPa"}, {"item": "두께", "value": 99, "unit": "mm"}]}
    p = parse.merge(q, parse.rules(q), got)
    assert not p.facts and not p.checks and [o["item"] for o in p.other] == ["압축강도"]


@pytest.mark.parametrize("junk", [{}, {"facts": None, "checks": None}, {"facts": [], "checks": ["x"], "other": [1]}])
def test_malformed_model_reply(parse, junk):
    q = "종단경사 5%"
    assert parse.merge(q, parse.rules(q), junk).checks


def test_unit_with_a_slash(parse):
    c = parse.rules("설계속도 60km/h 오목곡선 종단곡선 변화비율 21m/%").checks
    assert (c[0]["value"], c[0]["unit"]) == (21, "m/%")


def test_design_speed_can_be_the_value_under_review(parse):
    assert [c["property"] for c in parse.rules("도시지역 설계속도 30km/h로 했다").checks] == ["design_speed"]
    assert not parse.rules("설계속도 80km/h 도로에서 주의할 점은?").checks
