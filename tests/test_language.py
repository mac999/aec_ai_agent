import json
import re
from pathlib import Path

import pytest

from aec_agent.agent import build_agent
from aec_agent.config import load
from aec_agent.web.app import create_app
from aec_agent.web.language import LocalizedChat, load_packs, to_korean

WEB = Path(__file__).resolve().parents[1] / "aec_agent" / "web"
PACKS = load_packs(load()["profile"])
EN = PACKS["en"]
SLOT = re.compile(r"\{(\w+)\}")


@pytest.mark.parametrize("name", PACKS)
def test_packs_hold_the_same_keys_and_slots(name):
    a, b = PACKS["ko"]["text"], PACKS[name]["text"]
    assert a.keys() == b.keys()
    assert not [k for k in a if set(SLOT.findall(a[k])) != set(SLOT.findall(b[k]))]


def test_every_key_used_by_the_page_exists():
    html = "".join(p.read_text() for p in (WEB / "templates").glob("*.html"))
    js = "".join(p.read_text() for p in (WEB / "static").rglob("*.js"))
    used = set(re.findall(r'data-t(?:-\w+)?="([^"{]+)"', html)) | set(re.findall(r'\{\{ t\("([\w.]+)"\)', html))
    used |= set(re.findall(r'\bt\("([\w.]+)"[,)]', js)) | set(re.findall(r'\["((?:col)\.\w+)"', js))
    assert len(used) > 80 and not used - PACKS["ko"]["text"].keys()


def test_rule_vocabulary_is_translated(onto):
    words = [x["label"] for x in (*onto.properties.values(), *onto.conditions.values())]
    words += [v for c in onto.conditions.values() for v in c.get("values", []) if isinstance(v, str)]
    assert not [w for w in words if w not in EN["terms"]]
    notes = {r.note for r in onto.requirements if r.note} | {r.relief["when"] for r in onto.requirements if r.relief}
    assert not notes - EN["phrases"].keys()


class Chat:
    def __init__(self, reply=""):
        self.reply, self.seen = reply, []

    def stream(self, messages, **kw):
        self.seen.append((messages, kw))
        yield self.reply


def test_question_is_translated_only_when_numbers_survive():
    q = "Design speed 80 km/h, grade 6%"
    assert to_korean(Chat("설계속도 80km/h, 종단경사 6%"), EN, q) == "설계속도 80km/h, 종단경사 6%"
    assert to_korean(Chat("설계속도 80km/h, 종단경사 7%"), EN, q) == q
    assert to_korean(Chat("Speed 80, 6"), EN, q) == q
    for pack, text in ((EN, "종단경사 6%"), (EN, "8%"), (PACKS["ko"], q)):
        chat = Chat("x")
        assert to_korean(chat, pack, text) == text and not chat.seen


def test_view_adds_the_answer_rule_only_for_english(mini, fake_model):
    cfg, graph = mini
    model = fake_model([])
    client = create_app(cfg, build_agent(cfg, model, graph)).test_client()
    rule = EN["model"]["answer"]
    for lang, wanted in (("en", True), ("ko", False), ("zz", False), (None, False)):
        model.seen.clear()
        body = client.post("/api/ask", json={"question": "종단경사 6%", "lang": lang}).get_data(as_text=True)
        assert "event: done" in body
        assert (rule in model.seen[-1][0]["content"]) is wanted, lang
        assert rule not in model.seen[0][0]["content"]          # extraction prompt stays as evaluated


def test_json_calls_pass_through():
    class Model(Chat):
        def json(self, messages):
            return {"seen": messages}
    assert LocalizedChat(Model()).json(["m"]) == {"seen": ["m"]}


def test_page_carries_settings_but_not_prompts(mini, fake_model):
    cfg, graph = mini
    html = create_app(cfg, build_agent(cfg, fake_model([]), graph)).test_client().get("/").get_data(as_text=True)
    setup = json.loads(re.search(r'id="setup">(.*?)</script>', html, re.S)[1])
    assert setup["view"]["panels"].keys() == {"side", "graph", "input", "toc", "flowside", "flowlog"} and set(setup["packs"]) == set(PACKS)
    assert not any("model" in p for p in setup["packs"].values())
    assert html.count('role="separator"') == 5
