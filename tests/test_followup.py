import json

from aec_agent.agent import build_agent
from aec_agent.web.conversation import Conversation
from aec_agent.web.followup import read_history, spell_out, standalone

ASKED = [{"question": "고속도로 설계속도 100km/h에서 클로소이드 파라미터를 구해", "answer": "교각이 필요합니다 [S3]. 최소 길이는 55m입니다."}]
FULL = "고속도로 설계속도 100km/h에서 클로소이드 파라미터를 계산해"


def reply(question, follow_up=True):
    return [{"follow_up": follow_up, "question": question}]


def test_follow_up_becomes_a_whole_question(fake_model):
    m = fake_model(reply(FULL))
    assert standalone(m, "도로", ASKED, "100km/h 임. 계산해") == FULL
    assert "클로소이드" in m.seen[0][1]["content"] and "[S3]" not in m.seen[0][1]["content"]


def test_message_stays_as_typed_when_the_rewrite_is_not_safe(fake_model):
    q = "100km/h 임. 계산해"
    for bad in (reply(FULL + " 반지름 700m"), reply("클로소이드 파라미터를 계산해"), reply(FULL, False), reply(""), [{}]):
        assert standalone(fake_model(bad), "도로", ASKED, q) == q
    first = fake_model(reply(FULL))
    assert standalone(first, "도로", [], q) == q and not first.seen      # no model call on the first question


def test_works_without_a_model():
    class Down:
        def json(self, *a, **k):
            raise ConnectionError
    assert standalone(Down(), "도로", ASKED, "계산해") == "계산해"


def test_history_from_the_page_is_checked():
    limits = {"history_turns": 2, "history_answer_chars": 5, "question_chars": 9}
    turns = [{"question": str(i), "answer": "가" * 9} for i in range(4)]
    assert read_history(turns, limits) == [{"question": q, "answer": "가" * 5} for q in "23"]
    for bad in (None, "x", {}, [1, {"question": "a"}, {"question": 1, "answer": "b"}]):
        assert read_history(bad, limits) == []


def test_speed_typed_without_per_hour(cfg):
    rules = cfg["profile"]["vocabulary"]["shorthand"]
    for typed, full in (("설계속도 100km 에서", "설계속도 100km/h 에서"), ("설계속도는 80km이고", "설계속도는 80km/h이고"), ("시속 60킬로 도로", "시속 60km/h 도로")):
        assert spell_out(typed, rules) == full
    for same in ("설계속도 100km/h", "설계속도 100 km / h", "연장 100km 도로", "설계속도 100"):
        assert spell_out(same, rules) == same


def test_second_turn_is_searched_with_the_first(mini, fake_model):
    cfg, graph = mini
    first, second = "터널 숏크리트 압축강도 기준은?", "터널 숏크리트 28일 압축강도 기준은?"
    talk = Conversation(cfg, build_agent(cfg, fake_model([{}, *reply(second)]), graph), {"ko": {"text": {}}}, lambda x: x)
    done = dict(talk.events(first, [], {}, "ko"))["done"]
    assert done["turn"]["question"] == first
    events = list(talk.events("28일은?", [], done["context"], "ko", [done["turn"]]))
    assert any(k == "step" and d["step"] == "context" and d["detail"] == second for k, d in events)
    assert dict(events)["done"]["question"] == second and json.dumps(dict(events)["done"], ensure_ascii=False)
