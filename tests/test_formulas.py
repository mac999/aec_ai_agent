import pytest

from aec_agent.agent.parse import QuestionParser
from aec_agent.agent.verify import table_supports
from aec_agent.checker import convert
from aec_agent.formulas import Formulas, evaluate

TABLE = "최소두께는 표 4.8-1에 제시한 값 이상으로 하여야 한다.\n종류 | 최소두께 (mm)\n블록 표층 받침안정층 아스팔트 콘크리트 기층 | 100 25 150"


def test_formula_refuses_anything_but_arithmetic():
    assert evaluate("sqrt(R*L)", {"R": 460, "L": 60}) == pytest.approx(166.13, abs=0.01)
    for bad in ("__import__('os')", "R.real", "[R]", "open('x')"):
        with pytest.raises(ValueError):
            evaluate(bad, {"R": 1})


def test_clothoid_is_worked_out_and_checked_against_its_band(onto):
    rows = Formulas(onto).work({"curve_radius": 460.0, "transition_curve_length": 60.0}, ["clothoid_parameter"])
    assert [r["verdict"] for r in rows] == ["계산", "적합"] and rows[0]["value"] == "166.1m"
    rows = Formulas(onto).work({"curve_radius": 900.0, "clothoid_parameter": 250.0}, [])
    assert [r["verdict"] for r in rows] == ["조건부 적합"]          # 250 < 900/3
    assert Formulas(onto).work({"curve_radius": 460.0}, ["clothoid_parameter"]) == []


def test_clothoid_question_gets_a_calculation(mini, fake_model):
    from aec_agent.agent import build_agent
    cfg, graph = mini
    out = build_agent(cfg, fake_model([]), graph).run("곡선반지름 460m, 완화곡선 길이 60m일 때 클로소이드 파라미터 A값은?")
    calc = [v for v in out["verdicts"] if v["verdict"] == "계산"]
    assert calc and calc[0]["value"] == "166.1m"
    assert not [v for v in out["verdicts"] if v["verdict"] == "판단 불가"]      # inputs are not judged without conditions


def test_table_row_supports_a_limit_and_needs_the_words():
    assert table_supports("블록 표층 | 100", 100, TABLE)
    assert table_supports("최소두께는 표 4.8-1에 제시한 값 이상으로 하여야 한다. ... 블록 표층 ... 100", 100, TABLE)
    assert not table_supports("보조기층 100", 100, TABLE)
    assert not table_supports("지어낸 문장 ... 블록 표층 100", 100, TABLE)
    assert not table_supports("블록 표층", 100, TABLE)


def test_lux_and_micrometres_convert():
    assert convert(60, "럭스", "lux") == 60 and convert(0.1, "mm", "μm") == pytest.approx(100)


@pytest.mark.parametrize("q, item, value, unit", [
    ("고강도 숏크리트 28일 강도가 32MPa 나왔는데 합격이야?", "고강도 숏크리트 28일 강도", 32, "MPa"),
    ("「KCS 11 60 00 앵커」 기준으로 계획 최대시험하중 (설계하중을 기준으로 할 때) 값이 1.44배이다. 적합해?", "계획 최대시험하중", 1.44, "배"),
    ("터널 막장 작업장소 조도가 60럭스인데 문제 없나?", "터널 막장 작업장소 조도", 60, "럭스"),
])
def test_values_the_model_missed_are_read(q, item, value, unit):
    got = QuestionParser.values(q, set())
    assert got == [{"item": item, "value": value, "unit": unit}]


def test_design_speed_beside_another_value_is_a_condition(onto, cfg):
    p = QuestionParser(onto, cfg["profile"])
    q = "도시지역 설계속도 80km/h, 오른쪽 길어깨 1.2m로 하려는데 돼?"
    got = p.merge(q, p.rules(q), {})
    assert [c["property"] for c in got.checks] == ["right_shoulder_width"] and got.facts["design_speed"] == 80
    got = p.merge("도시지역 설계속도 80km/h", p.rules("도시지역 설계속도 80km/h"),
                  {"checks": [{"property": "lane_width", "value": 80, "unit": "m"}]})
    assert [c["property"] for c in got.checks] == ["design_speed"]


def test_prohibition_states_upper_bound():
    from aec_agent.agent.verify import states
    assert states("미만", "노상면의 변형량은 5mm 이상 발생하여서는 안 된다")
    assert not states("미만", "주입 차단 후 5분 이상 압력이 저하되지 않아야 한다")
    assert states("이상", "주입 차단 후 5분 이상 압력이 저하되지 않아야 한다")


def test_unit_must_fit_property():
    from aec_agent.agent.parse import fits
    assert fits("mm", "m") and fits("", "m") and not fits("배", "m")


def test_photo_reading_is_not_read_as_values(onto, cfg):
    parser = QuestionParser(onto, cfg["profile"])
    q = "사진에 적힌 측정값이 기준에 맞는지 답해 줘.\n[사진 판독] 측정: 24배, 조건 돌발상황 발생 시 자동으로 최대 1,000m"
    p = parser.merge(q, parser.rules(q), {})
    assert not p.other


def test_symbol_between_name_and_value(onto, cfg):
    p = QuestionParser(onto, cfg["profile"]).rules("평면곡선 반지름 R=460m, 완화곡선 길이 L=60m일 때 클로소이드 파라미터 A는?")
    assert {c["property"]: c["value"] for c in p.checks} == {"curve_radius": 460.0, "transition_curve_length": 60.0}
    assert "clothoid_parameter" in p.asks
