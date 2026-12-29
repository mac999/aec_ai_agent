"""The password that closes a public web view, and profiles built on another one."""
import base64

import pytest

from aec_agent import config
from aec_agent.agent import build_agent
from aec_agent.web.app import create_app


@pytest.fixture
def make(mini, fake_model):
    cfg, graph = mini

    def build(required=False):
        c = cfg.override({"web.access.required": required})
        return create_app(c, build_agent(c, fake_model([]), graph)).test_client()
    return build


def basic(password):
    return {"Authorization": "Basic " + base64.b64encode(f"guest:{password}".encode()).decode()}


def test_everything_but_the_health_check_needs_the_password(make, monkeypatch):
    monkeypatch.setenv("AEC_PASSWORD", "정답-is-long-enough")
    c = make(required=True)
    for url in ("/", "/api/data", "/static/style.css", "/original?id=x", "/nothing"):
        assert c.get(url).status_code == 401, url
        assert c.get(url, headers=basic("wrong")).status_code == 401, url
    assert c.post("/api/ask", json={"question": "x"}).status_code == 401
    assert c.get("/", headers=basic("정답-is-long-enough")).status_code == 200
    assert c.get("/healthz").status_code == 200


def test_a_public_view_does_not_start_without_one(make, monkeypatch):
    for value in ("", "short"):
        monkeypatch.setenv("AEC_PASSWORD", value)
        with pytest.raises(RuntimeError, match="AEC_PASSWORD"):
            make(required=True)
    monkeypatch.delenv("AEC_PASSWORD")
    assert make().get("/").status_code == 200


def test_the_demo_profile_is_the_road_agent_with_other_settings():
    road, demo = config.load(agent="road"), config.load(agent="road-demo")
    assert demo["profile"]["text"] == road["profile"]["text"] and demo.at("graph.name") == road.at("graph.name")
    assert demo.at("llm.backend") == "ollama" and not demo.at("web.access.required") and not demo.at("web.flow.run") and not demo.at("web.flow.edit")
    for key in ("llm.base_url", "vision.base_url", "retrieval.embed_url"):
        assert demo.at(key).startswith("http://127.0.0.1:")
