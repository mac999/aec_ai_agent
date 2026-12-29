import pytest

from aec_agent.graph import GRAPHS
from aec_agent.web.app import create_app

NODES = [{"id": "a", "label": "Clause", "title": "A'\"", "chunks": ["1"]}, {"id": "b", "label": "Clause", "title": "B"}, {"id": "n", "label": "Norm", "title": "N"}]
EDGES = [{"src": "a", "rel": "REFERS_TO", "dst": "b"}, {"src": "n", "rel": "HAS_CLAUSE", "dst": "a"}]


@pytest.mark.parametrize("backend", ["memory", "falkordb"])
def test_backends_agree(cfg, backend):
    try:
        g = GRAPHS.create(backend, {**cfg["graph"], "name": "aec_test"})
        g.load(NODES, EDGES)
    except Exception as e:
        if backend == "memory":
            raise
        pytest.skip(f"FalkorDB not reachable: {e}")
    g.load(NODES, EDGES)                       # a reload replaces, never doubles
    assert g.stats() == {"nodes": {"Clause": 2, "Norm": 1}, "edges": {"REFERS_TO": 1, "HAS_CLAUSE": 1}}
    got = g.neighbours(["a"], ["REFERS_TO"])
    assert [(e["dst"], e["node"]["title"]) for e in got] == [("b", "B")]
    s = g.subgraph(["a"])
    assert {n["id"] for n in s["nodes"]} == {"a", "b", "n"} and len(s["edges"]) == 2
    if backend == "falkordb":
        g.g.delete()


@pytest.fixture
def client(mini, fake_model):
    from aec_agent.agent import build_agent
    cfg, graph = mini
    return create_app(cfg, build_agent(cfg, fake_model([]), graph)).test_client()


def test_ask_streams_steps_then_result(client):
    body = client.post("/api/ask", json={"question": "설계속도 80km/h 주간선도로 평지 종단경사 6%"}).get_data(as_text=True)
    kinds = [ln[7:] for ln in body.split("\n") if ln.startswith("event: ")]
    assert kinds[0] == "step" and kinds[-1] == "done" and {"sources", "verdicts", "token"} <= set(kinds)
    assert "부적합" in body


def test_bad_requests(client):
    assert client.post("/api/ask", json={}).status_code == 400
    assert client.post("/api/ask", data="{", content_type="application/json").status_code == 400
    assert client.post("/api/ask", json={"question": "x"}, headers={"Origin": "http://evil.example"}).status_code == 403


def test_pages(client):
    for url in ("/", "/api/search?q=숏크리트", "/api/search?q=", "/api/graph", "/api/evaluation"):
        assert client.get(url).status_code == 200, url
