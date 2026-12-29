from aec_agent.agent import build_agent
from aec_agent.agent.verify import quote_supports, verify

Q = "터널 숏크리트 28일 압축강도 18MPa면 기준에 맞아?"
OTHER = {"other": [{"item": "숏크리트 압축강도", "value": 18, "unit": "MPa"}]}


def found(**kw):
    return {"items": [{"index": 0, "source": "S1", "quote": "재령 28일 압축강도는 21 MPa 이상", "limit": 21, "unit": "MPa",
                       "qualifier": "이상", "applies": "yes", "condition": "", **kw}]}


def run(mini, model, q=Q, ctx=None):
    cfg, graph = mini
    return build_agent(cfg, model, graph).run(q, ctx)


def test_value_is_judged_against_the_current_edition(mini, fake_model):
    r = run(mini, fake_model([OTHER, found()]))
    assert r["verdicts"][0]["verdict"] == "부적합" and r["verdicts"][0]["cite"] == "S1"
    assert all("구판" not in s["title"] for s in r["sources"])


def test_invented_quote_gives_no_verdict(mini, fake_model):
    r = run(mini, fake_model([OTHER, found(quote="압축강도는 15 MPa 이상이면 된다", limit=15)]))
    assert r["verdicts"][0]["verdict"] == "판단 불가"


def test_unclear_condition_gives_no_verdict(mini, fake_model):
    assert run(mini, fake_model([OTHER, found(applies="unclear")]))["verdicts"][0]["verdict"] == "판단 불가"


def test_reference_is_followed_and_absent_standard_is_reported(mini, fake_model):
    r = run(mini, fake_model([]), "숏크리트 재령 28일 압축강도")
    assert any(s["via"] == "reference" or s["clause"] == "2.3" for s in r["sources"])
    assert "KDS 99 99 99" in run(mini, fake_model([]), "KCS 44 50 05 다짐")["absent"]


def test_follow_up_supplies_the_missing_fact(mini, fake_model):
    a = run(mini, fake_model([]), "설계속도 80km/h에서 곡선반지름 250m")
    assert a["verdicts"][0]["missing"] == ["적용 최대 편경사"] and a["context"]["expecting"] == ["max_superelevation"]
    b = run(mini, fake_model([]), "편경사는 8%야", a["context"])
    assert b["verdicts"][0]["verdict"] == "적합"


def test_works_without_a_model(mini):
    class Down:
        def json(self, *a, **k):
            raise ConnectionError
        stream = json
    r = run(mini, Down(), "설계속도 80km/h 주간선도로 평지 종단경사 6%")
    assert r["verdicts"][0]["verdict"] == "부적합" and "부적합" in r["answer"]


def test_switches_remove_parts(mini, fake_model):
    cfg, graph = mini
    alone = cfg.override({"agent.use_retrieval": False, "agent.use_graph": False, "agent.use_rules": False})
    r = build_agent(alone, fake_model([]), graph).run("종단경사 6%")
    assert r["sources"] == [] and r["verdicts"] == []


def test_verify_flags_ghosts_and_loose_numbers():
    v = verify("기준은 21MPa이며 [S1] 두께는 77mm다 [S9].", [{"cite": "S1"}], "21 MPa")
    assert v == {"cited": ["S1"], "ghost": ["S9"], "unsupported_numbers": ["77"]}
    assert quote_supports("압축강도는 21 MPa", 21, "재령 28일 압축강도는 21 MPa 이상")
    assert not quote_supports("압축강도는 21 MPa", 25, "재령 28일 압축강도는 21 MPa 이상")
