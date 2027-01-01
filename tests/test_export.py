import io

import pytest

from aec_agent.web.app import create_app
from aec_agent.web.batch import BatchError, read_table

TURN = {"question": "종단경사 6% 적합해?", "answer": "부적합입니다 [S1].",
        "verdicts": [{"item": "종단경사", "value": "6%", "verdict": "부적합", "reason": "기준 4% 이하", "clause": "제25조", "cite": "S1"}],
        "sources": [{"cite": "S1", "title": "도로의 구조·시설 기준에 관한 규칙", "clause": "제25조", "clause_title": "종단경사", "text": "차도의 종단경사는 ..."}]}


@pytest.fixture
def client(mini, fake_model):
    from aec_agent.agent import build_agent
    cfg, graph = mini
    return create_app(cfg.override({"web.readiness.probe": False}), build_agent(cfg, fake_model([]), graph)).test_client()


def test_reports_carry_the_review_and_no_author(client):
    import pymupdf
    from docx import Document
    r = client.post("/api/report", json={"format": "docx", "lang": "ko", "turn": TURN})
    d = Document(io.BytesIO(r.data))
    assert r.status_code == 200 and d.core_properties.author == "" and "부적합" in "".join(c.text for c in d.tables[0]._cells)
    r = client.post("/api/report", json={"format": "pdf", "lang": "en", "turn": TURN})
    pdf = pymupdf.open(stream=r.data, filetype="pdf")
    assert "기준 4% 이하" in pdf[0].get_text() and not pdf.metadata["producer"] and not pdf.metadata["author"]
    assert client.post("/api/report", json={"format": "exe", "turn": TURN}).status_code == 400


def test_batch_reads_columns_and_streams_rows(client):
    csv = "항목,값,단위,조건\n종단경사,6,%,설계속도 80km/h 주간선도로 평지\n종단경사,3,%,설계속도 80km/h 주간선도로 평지\n".encode()
    body = client.post("/api/batch", data={"table": (io.BytesIO(csv), "t.csv")}).get_data(as_text=True)
    assert body.count("event: row\n") == 2 and "부적합" in body and "event: done" in body
    x = client.post("/api/batch/xlsx", json={"lang": "ko", "rows": [{"question": "q", "verdicts": TURN["verdicts"]}]})
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(x.data)).active
    assert ws.cell(2, 5).value == "부적합" and ws.parent.properties.creator in ("", None)


@pytest.mark.parametrize("name, data, code", [("a.txt", b"x", "error.batch_file"), ("a.csv", "항목\n".encode(), "error.batch_empty"),
                                              ("a.csv", "비고,메모\n1,2\n".encode(), "error.batch_columns")])
def test_batch_refuses_what_it_cannot_read(name, data, code):
    with pytest.raises(BatchError, match=code):
        read_table(name, data, 10)


def test_ready_reports_state(client):
    assert client.get("/api/ready").get_json()["ready"] is True
