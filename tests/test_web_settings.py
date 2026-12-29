"""Values in config/web.json reach the pages, and a profile can change them."""
import json
import re

import pytest

from aec_agent import config
from aec_agent.agent import build_agent
from aec_agent.config import write_jsonl
from aec_agent.web.app import create_app
from aec_agent.web.conversation import read_context


@pytest.fixture
def app(mini, fake_model, tmp_path):
    cfg, graph = mini
    (tmp_path / "datasets").mkdir()

    def make(**changes):
        c = cfg.override({f"web.{k.replace('__', '.')}": v for k, v in changes.items()})
        return create_app(c, build_agent(c, fake_model([]), graph)).test_client()
    return make


def test_pages_follow_the_settings(app):
    html = app(tabs=["search", "chat"], colors__light__accent="#123456", limits__question_chars=77).get("/").get_data(as_text=True)
    assert re.findall(r'data-tab="(\w+)"', html) == ["search", "chat"]
    assert "--accent:#123456;" in html and 'maxlength="77"' in html
    setup = json.loads(re.search(r'id="setup">(.*?)</script>', html, re.S)[1])
    assert setup["view"]["tabs"] == ["search", "chat"] and not re.search(r'"_\w+":', json.dumps(setup["view"]))
    assert not {"host", "port"} & setup["view"].keys()


def test_limits_are_applied(app, tmp_path):
    write_jsonl(tmp_path / "datasets" / "rag" / "passages.jsonl", [{"id": str(i), "note": "x" * 50} for i in range(9)])
    (tmp_path / "datasets" / "manifest.json").write_text('{"rag": {"passages": 9}}')
    c = app(limits__page_size=3, limits__page_size_max=5, limits__search_results=1, limits__summary_chars=4,
            datasets__fields={"passages": [["text", "note", "bad"]]})
    assert len(c.get("/api/datasets/rag/passages").json["rows"]) == 3
    assert len(c.get("/api/datasets/rag/passages?limit=999").json["rows"]) == 5
    assert c.get("/api/datasets/rag/passages").json["rows"][0]["fields"][0]["look"] == "bad"
    assert len(c.get("/api/search?q=압축강도").json) == 1


def test_graph_limits_are_applied(app):
    url = "/api/graph/network?id=norm:d/KDS 27 30 00 터널 지보재&hops=9&per=99"
    assert {n["hop"] for n in app(map__max_hops=1).get(url).json["nodes"]} == {0, 1}
    assert len(app(map__max_nodes=2).get(url).json["nodes"]) == 2


def test_every_agent_can_have_its_own_view(tmp_path):
    road = config.load_data("config/agents/road.json")
    path = tmp_path / "other.json"
    path.write_text(json.dumps({**road, "settings": {**road["settings"], "web.port": 5055, "web.theme": "dark"}}, ensure_ascii=False))
    main = json.loads((config.ROOT / "config" / "config.json").read_text())
    (tmp_path / "config.json").write_text(json.dumps({**main, "agent_profile": str(path)}))
    cfg = config.load(tmp_path / "config.json")
    assert cfg.at("web.port") == 5055 and cfg.at("web.theme") == "dark" and cfg.at("web.limits.page_size") == 20


def test_errors_are_named_so_the_page_can_translate_them(app):
    c = app()
    assert c.post("/api/ask", json={}).json == {"error": "error.empty"}
    assert c.get("/api/graph/node?id=none").status_code == 404


def test_context_from_the_page_is_checked():
    good = {"facts": {}, "checks": [], "asks": [], "expecting": []}
    assert read_context(json.dumps(good)) == good == read_context(good)
    for bad in ("{", "[]", None, {"facts": {}}, 3):
        assert read_context(bad) == {}


def test_queries_and_agent_do_not_know_the_web():
    for part in ("queries", "agent", "pipeline", "graph", "retrieval", "usecases", "exporters", "collectors", "flows"):
        for p in (config.ROOT / "aec_agent" / part).glob("*.py"):
            assert not re.search(r"flask|from \.+web", p.read_text(encoding="utf-8")), p


def test_page_scripts_do_not_share_names():
    """Scripts of a page share one scope: a name declared twice stops the second file from loading."""
    static = config.ROOT / "aec_agent" / "web" / "static" / "js"
    seen = {}
    for p in sorted(static.glob("*.js")):
        if p.name == "document.js":                 # loaded on a page of its own
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"(?:async )?(?:const|let|class|function) (\w+)", line)
            if m:
                assert m[1] not in seen, f"{m[1]} is in {seen[m[1]]} and {p.name}"
                seen[m[1]] = p.name
    assert len(seen) > 50
