import json

import pytest

from aec_agent.evaluation import Evaluator, mcnemar
from aec_agent.usecases.graders import evidence_rank, grade_numeric, grade_verdict


@pytest.mark.parametrize("answer,gold,ok", [
    ("최소 0.1 m 이상입니다", {"value": 100, "unit": "mm"}, True),
    ("100mm 이상", {"value": 100, "unit": "mm"}, True),
    ("1,000 mm 이상", {"value": 1, "unit": "m"}, True),
    ("100 MPa 이상", {"value": 100, "unit": "mm"}, False),
    ("확인할 수 없습니다", {"value": 5, "unit": "m"}, False),
    ("최소 시속 50킬로미터 이상", {"value": 50, "unit": "km/h"}, True),
    ("거리는 50킬로미터", {"value": 50, "unit": "km/h"}, False),
    ("5분 이상", {"value": 5, "unit": "분"}, True),
    ("5퍼센트 이하", {"value": 5, "unit": "%"}, True)])
def test_numeric(answer, gold, ok):
    assert grade_numeric(answer, gold) is ok


@pytest.mark.parametrize("answer,label", [("부적합입니다. 적합하려면", "부적합"), ("조건부 적합", "조건부 적합"), ("**적합**", "적합"),
                                          ("적합 여부를 확인할 수 없습니다", "판단 불가"), ("판단 불가", "판단 불가")])
def test_verdict(answer, label):
    assert grade_verdict(answer, {"verdict": label})


def test_evidence_rank():
    src = [{"title": "A", "clause": "1", "text": "두께 5"}, {"title": "B", "clause": "제3조", "text": "폭은 3 m 이상"}]
    assert evidence_rank(src, {"meta": {}, "evidence": ["폭은3m"], "doc": ""}) == 2
    assert evidence_rank(src, {"meta": {"clause": "제3조"}, "evidence": [], "doc": "B"}) == 2


def test_mcnemar():
    assert mcnemar(0, 0) == 1 and mcnemar(10, 0) == pytest.approx(2 / 1024) and mcnemar(5, 5) == 1


def test_before_after_comparison(cfg, tmp_path):
    """Two stub systems on a frozen key: the paired counts and resume must hold."""
    (tmp_path / "keys").mkdir()
    uc = tmp_path / "uc"
    uc.mkdir()
    (uc / "u.json").write_text(json.dumps({"id": "u", "title": "t", "builder": "x", "grader": "numeric"}))
    items = [{"id": str(i), "usecase": "u", "question": str(i), "gold": {"value": 5, "unit": "m"}, "evidence": ["5m"],
              "doc": "", "code": "", "meta": {}} for i in range(8)]
    (tmp_path / "keys" / "u.jsonl").write_text("\n".join(map(json.dumps, items)))
    c = cfg.override({"paths.output": str(tmp_path), "paths.answer_keys": str(tmp_path / "keys"), "usecases": str(uc),
                      "evaluation.systems": {"before": {"set": {"agent.use_graph": False}}, "after": {"set": {}}, "other": {"set": {}, "only": []}}, "evaluation.baseline": "before"})
    calls = []

    class Stub:
        def __init__(self, good):
            self.good = good

        def run(self, q, **kw):
            calls.append(q)
            right = self.good or int(q) < 2
            return {"answer": "5 m" if right else "모름", "verdicts": [], "sources": [{"title": "", "clause": "", "text": "5 m"}],
                    "checks": {"ghost": [], "unsupported_numbers": []}, "trace": [], "perf": {"model_failures": 0}}
    ev = Evaluator(c, build=lambda k: Stub(k.at("agent.use_graph")))
    cell = next(x for x in ev.run()["table"] if x["system"] == "after" and x["usecase"] == "u")
    assert (cell["correct"], cell["wins"], cell["losses"]) == (8, 6, 0) and cell["p"] == pytest.approx(0.03125)
    ev.run()
    assert len(calls) == 16          # nothing was asked twice


def test_evidence_span_stays_on_its_line():
    from aec_agent.usecases.kcbench import span
    ctx = "4.2 두께\n(1) 표층의 두께는 100 mm 이상으로 하여야 한다.\n4.3 폭"
    assert span(ctx, ctx.index("100")) == "(1)표층의두께는100mm이상으로하여야"


def test_a_dead_model_stops_the_run_instead_of_scoring(cfg, tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "uc").mkdir()
    (tmp_path / "uc" / "u.json").write_text(json.dumps({"id": "u", "title": "", "builder": "x", "grader": "numeric"}))
    (tmp_path / "keys" / "u.jsonl").write_text("\n".join(json.dumps(
        {"id": str(i), "usecase": "u", "question": "q", "gold": {"value": 5, "unit": "m"}, "evidence": [], "doc": "", "code": "", "meta": {}})
        for i in range(30)))
    c = cfg.override({"paths.output": str(tmp_path), "paths.answer_keys": str(tmp_path / "keys"), "usecases": str(tmp_path / "uc")})

    class Dead:
        def run(self, q, **kw):
            return {"perf": {"model_failures": 1}}
    with pytest.raises(RuntimeError, match="nothing was scored"):
        Evaluator(c, build=lambda k: Dead()).run()
    assert not (tmp_path / "evaluation" / "summary.json").exists()


def test_bulk_work_does_not_use_the_shared_server(cfg):
    assert cfg.for_batch().at("llm.base_url") != cfg.at("llm.base_url")


@pytest.mark.parametrize("text,want", [("변형량은 5 mm 이상 발생하여서는 안 된다.", "미만"), ("두께는 5 mm 이상으로 하여야 한다.", "이상"),
                                       ("틈은 5mm 이상 벌어지지 않도록 한다.", "미만"), ("15 mm 이상은 안 된다", "이상")])
def test_a_denied_limit_is_turned_round(text, want):
    from aec_agent.usecases.verdict import effective
    assert effective(text, 5.0, "mm", "이상") == want


def test_shown_fields_do_not_reach_the_model(mini, fake_model):
    """Every passage field outside ANSWER_FIELDS may change without changing what is found or asked."""
    from aec_agent.agent import build_agent
    from aec_agent.config import read_jsonl, write_jsonl
    from aec_agent.evaluation import ANSWER_FIELDS
    cfg, graph = mini
    path = cfg.path("output") / "corpus" / "chunks.jsonl"

    def look():
        model = fake_model([{}, {"items": []}])
        r = build_agent(cfg, model, graph).run("숏크리트 압축강도 시험은 몇 회 실시하나? 두께 5 mm")
        return model.seen, [s["id"] for s in r["sources"]], r["checks"], Evaluator(cfg).corpus_version
    before, rows = look(), read_jsonl(path)
    assert before[1]
    write_jsonl(path, [{**{k: v if k in ANSWER_FIELDS else "changed" for k, v in r.items()}, "added": 1} for r in rows])
    assert look() == before
    write_jsonl(path, [{**rows[0], "text": rows[0]["text"] + " 추가"}, *rows[1:]])
    assert Evaluator(cfg).corpus_version != before[3]
