"""Pages a person uses to check the data: datasets, graph, answer keys, documents."""
import json

import numpy as np
import pytest

from aec_agent.collectors import locate
from aec_agent.config import read_jsonl, write_jsonl
from aec_agent.graph import GRAPHS
from aec_agent.queries import datasets
from aec_agent.web.app import create_app


@pytest.fixture
def client(mini, fake_model, tmp_path, monkeypatch):
    from aec_agent.agent import build_agent
    cfg, graph = mini
    d = tmp_path / "datasets"
    write_jsonl(d / "finetune" / "train_dpo.jsonl", [
        {"id": f"r{i}", "prompt": f"질문 {i}", "chosen": "맞는 답", "rejected": "틀린 답", "source_doc_ids": ["문서"]} for i in range(30)])
    rows = read_jsonl(tmp_path / "corpus" / "chunks.jsonl")
    write_jsonl(d / "vector" / "payload.jsonl", rows)
    np.save(d / "vector" / "vectors.npy", np.eye(len(rows), 8, dtype=np.float32))
    (d / "manifest.json").write_text(json.dumps({"finetune": {"train_dpo": 30}, "vector": {"vectors": len(rows)}}))
    monkeypatch.setattr(datasets, "embed", lambda texts, c: np.eye(8, dtype=np.float32)[1:2])
    # Real answer keys, answers made up here.
    it = read_jsonl(cfg.path("answer_keys") / "uc_design_check.jsonl")[0]
    img = read_jsonl(cfg.path("answer_keys") / "uc_image_design.jsonl")[0]
    write_jsonl(tmp_path / "evaluation" / "agent.jsonl", [
        {"id": it["id"], "usecase": it["usecase"], "answer": "", "verdicts": [{"verdict": it["gold"]["verdict"]}], "rank": 1, "seconds": 1.0, "source_ids": ["c4", "gone"]},
        {"id": img["id"], "usecase": img["usecase"], "answer": "모르겠습니다", "verdicts": [], "rank": None, "seconds": 1.0}])
    c = create_app(cfg, build_agent(cfg, fake_model([]), graph)).test_client()
    c.item, c.image = it, img
    return c


def test_dataset_rows_are_paged_and_searched(client):
    d = client.get("/api/datasets/finetune/train_dpo?offset=20&limit=20").json
    assert d["total"] == 30 and len(d["rows"]) == 10 and d["rows"][0]["n"] == 21
    assert [f["look"] for f in d["rows"][0]["fields"]] == ["long", "good", "bad"]
    assert client.get("/api/datasets/finetune/train_dpo?q=질문 7").json["total"] >= 1


def test_only_exported_files_are_served(client):
    for url in ("/api/datasets/finetune/nope", "/api/datasets/other/x", "/api/datasets/..%2Fcorpus/chunks", "/api/datasets/finetune/..%2F..%2Fcorpus%2Fchunks"):
        assert client.get(url).status_code == 404, url


def test_vector_search_returns_scores_and_links(client):
    d = client.get("/api/vectors/nearest?q=시험").json
    assert d["rows"][0]["n"] == 2 and d["rows"][0]["score"] == 1 and d["rows"][0]["links"]["view"].startswith("/document?")
    assert 1 not in {r["n"] for r in client.get("/api/vectors/nearest?row=1").json["rows"]}
    assert d["rows"][0]["vector"]["length"] == 1
    assert client.get("/api/vectors/nearest").status_code == 400 and client.get("/api/vectors/nearest?row=999").status_code == 404


@pytest.mark.parametrize("backend", ["memory", "falkordb"])
def test_graph_browsing(cfg, backend):
    nodes = [{"id": "a", "label": "Clause", "title": "압축강도 시험", "no": "2.3", "chunks": ["1"]}, {"id": "b", "label": "Clause", "title": "다짐"},
             {"id": "n", "label": "Norm", "title": "KCS 14 20 10", "code": "KCS 14 20 10"}]
    edges = [{"src": "a", "rel": "REFERS_TO", "dst": "b"}, {"src": "n", "rel": "HAS_CLAUSE", "dst": "a"}, {"src": "n", "rel": "HAS_CLAUSE", "dst": "b"}]
    try:
        g = GRAPHS.create(backend, {**cfg["graph"], "name": "aec_test_browse"})
        g.load(nodes, edges)
    except Exception as e:
        if backend == "memory":
            raise
        pytest.skip(f"FalkorDB not reachable: {e}")
    try:
        assert g.find("Clause")["total"] == 2 and [n["id"] for n in g.find("Clause", "강도 2.3")["nodes"]] == ["a"]
        assert g.find("Clause", "", 1, 1)["nodes"][0]["id"] == "b"
        r = g.relations("HAS_CLAUSE", "다짐")
        assert r["total"] == 1 and (r["edges"][0]["src"]["id"], r["edges"][0]["dst"]["id"]) == ("n", "b")
        a = g.around("a")
        assert a["node"]["no"] == "2.3" and [(x["rel"], x["out"], x["total"]) for x in a["links"]] == [("HAS_CLAUSE", False, 1), ("REFERS_TO", True, 1)]
        assert g.around("n", 1)["links"][0]["total"] == 2 and len(g.around("n", 1)["links"][0]["nodes"]) == 1
        assert g.around("none") is None
    finally:
        if backend == "falkordb":
            g.g.delete()


def test_answer_key_review(client):
    rows = {r["id"]: r for r in client.get("/api/evaluation/items?usecase=all").json}
    assert rows[client.item["id"]]["right"] == {"agent": True} and rows[client.image["id"]]["right"] == {"agent": False}
    assert {r["usecase"] for r in client.get("/api/evaluation/items?usecase=uc_design_check").json} == {"uc_design_check"}
    d = client.get("/api/evaluation/item?id=" + client.item["id"]).json
    assert d["gold"] == client.item["gold"] and d["answers"][0]["right"] and [s["id"] for s in d["answers"][0]["sources"]] == ["c4"]
    assert client.get("/api/evaluation/image?id=" + client.image["id"]).mimetype == "image/jpeg"
    for url in ("/api/evaluation/item?id=x", "/api/evaluation/image?id=../../config/config.json", "/api/evaluation/image?id=" + client.item["id"]):
        assert client.get(url).status_code == 404


def test_statute_links_open_at_the_article():
    url, exact = locate("https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=1", "도로의 구조·시설 기준에 관한 규칙", "제12조의2")
    from urllib.parse import unquote
    assert exact and unquote(url) == "https://www.law.go.kr/법령/도로의구조ㆍ시설기준에관한규칙/제12조의2"
    assert locate("https://www.molit.go.kr/x?idx=1", "KDS", "3.1") == ("https://www.molit.go.kr/x?idx=1", False)


def test_document_viewer(client):
    page = client.get("/document?id=d/KCS 44 50 05 아스팔트&chunk=c6")
    assert page.status_code == 200 and "3.1" in page.get_data(as_text=True)
    assert client.get("/api/document?id=d/KCS 44 50 05 아스팔트").json[0]["no"] == "3.1"
    for url in ("/document?id=../../etc/passwd", "/api/document?id=x", "/original?id=../config.json", "/original?id=d/KCS 44 50 05 아스팔트"):
        assert client.get(url).status_code == 404, url


def test_answer_sources_carry_links(client):
    body = client.post("/api/ask", json={"question": "숏크리트 압축강도"}).get_data(as_text=True)
    sources = next(json.loads(b.split("data: ", 1)[1]) for b in body.split("\n\n") if b.startswith("event: sources"))
    assert all(s["links"]["view"] for s in sources)


def test_pdf_pages_are_drawn_here(cfg):
    from aec_agent.queries.library import Library
    doc = "road/도로의 구조 시설 기준에 관한 규칙 해설"
    lib = Library(cfg, [])
    if not lib.file(doc):
        pytest.skip("documents not collected")
    assert lib.page_count(doc) > 363 and lib.page_image(doc, 363)[:4] == b"\x89PNG"
    assert lib.page_count("road/도로의 구조·시설 기준에 관한 규칙") == 0


def test_network_by_hops_and_hubs():
    from aec_agent.graph.memory import MemoryGraph
    from aec_agent.queries.graph import neighbourhood
    g = MemoryGraph()
    g.load([{"id": "n", "label": "Norm", "title": "N"}, *({"id": f"c{i}", "label": "Clause", "title": str(i)} for i in range(9)), {"id": "l", "label": "Limit", "value": 1}],
           [*({"src": "n", "rel": "HAS_CLAUSE", "dst": f"c{i}"} for i in range(9)), {"src": "c0", "rel": "STATES", "dst": "l"}, {"src": "c0", "rel": "REFERS_TO", "dst": "c8"}])
    one = neighbourhood(g, "c0", 1, 4)
    assert {n["id"]: n["hop"] for n in one["nodes"]} == {"c0": 0, "n": 1, "l": 1, "c8": 1} and one["nodes"][0]["hidden"] == 0
    two = neighbourhood(g, "c0", 2, 4)
    hub = next(n for n in two["nodes"] if n["id"] == "n")
    assert {"c1", "c2", "c3"} <= {n["id"] for n in two["nodes"]} and hub["hidden"] == 4      # 9, less c0-c3 and c8
    only = neighbourhood(g, "c0", 3, 4, ["STATES"])
    assert {n["id"] for n in only["nodes"]} == {"c0", "l"} and only["edges"] == [{"src": "c0", "rel": "STATES", "dst": "l"}]
    assert neighbourhood(g, "zz") is None


def test_ontology_view(tmp_path):
    from aec_agent.queries.graph import schema
    (tmp_path / "edge_Clause_REFERS_TO_Norm.csv").write_text("src,dst\na,b\nc,d\n")
    s = schema(tmp_path, {"nodes": {"Clause": 2, "Norm": 2}, "edges": {}})
    assert s["edges"] == [{"src": "Clause", "rel": "REFERS_TO", "dst": "Norm", "count": 2}]
