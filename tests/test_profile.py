"""The program carries no subject of its own: a profile turns it into another agent."""
import json

import pytest

from aec_agent import config
from aec_agent.agent import build_agent
from aec_agent.agent.parse import QuestionParser
from aec_agent.ontology import Ontology


def test_profile_settings_are_laid_over_the_common_file(cfg):
    assert cfg["ontology"] == cfg["profile"]["settings"]["ontology"]
    assert "ontology" not in json.loads((config.ROOT / "config" / "config.json").read_text())
    with pytest.raises(FileNotFoundError):
        config.load(agent="no_such_agent")


@pytest.fixture
def other(tmp_path):
    onto = {"norm": {"id": "F", "title": "소화설비 기준"}, "rules": [
                {"id": "flow", "property": "flow", "clause": "2.1", "op": ">=", "value": 130}],
            "conditions": {"use": {"label": "용도", "values": ["공장", "창고"]}},
            "properties": {"flow": {"label": "방수량", "unit": "%", "aliases": ["방수량"]}}}
    path = tmp_path / "onto.json"
    path.write_text(json.dumps(onto, ensure_ascii=False))
    return Ontology(path), {"prompts": {"role": "소방 검토 전문가", "role_alone": "소방 전문가", "subject": "소방", "documents": "소방 문서"},
                            "vocabulary": {"synonyms": {"use": {"물류": "창고"}, "terrain": {"평지": "평지"}}}}


def test_parser_uses_the_profile_vocabulary(other):
    p = QuestionParser(*other)
    got = p.rules("물류 창고 평지 소형차, 방수량 100%")
    assert got.facts == {"use": "창고"} and got.checks[0]["property"] == "flow"
    assert p.prompt("x")[0]["content"].startswith("소방 질문에서")


def test_prompts_name_the_agent_in_the_profile(mini, fake_model, other):
    cfg, graph = mini
    c = config.Config({**cfg, "profile": other[1]})
    model = fake_model([])
    build_agent(c, model, graph).run("숏크리트 기준")
    system = model.seen[-1][0]["content"]
    assert system.startswith("너는 소방 검토 전문가다.") and "도로" not in system
