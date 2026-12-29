import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aec_agent  # noqa: E402,F401  (adds the project-local packages)
from aec_agent.config import load  # noqa: E402
from aec_agent.ontology import Ontology  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load()


@pytest.fixture(scope="session")
def onto(cfg):
    return Ontology(cfg["ontology"])


class FakeModel:
    """Stands in for the language model; records what it was sent."""

    def __init__(self, replies=(), text="기준은 21MPa 이상입니다 [S1]."):
        self.replies, self.text, self.seen = list(replies), text, []

    def json(self, messages, **kw):
        self.seen.append(messages)
        return self.replies.pop(0) if self.replies else {}

    def stream(self, messages, **kw):
        self.seen.append(messages)
        yield from (self.text[i:i + 5] for i in range(0, len(self.text), 5))


@pytest.fixture
def fake_model():
    return FakeModel


def chunk(id, title, clause, text, code="", current=True, **kw):
    return {"id": id, "doc_id": "d/" + title, "title": title, "code": code, "clause": clause, "clause_title": kw.get("ct", ""),
            "path": [], "part": 0, "text": text, "url": "", "published": "2025-01-01", "caution": "", "origin": "collected",
            "category": "x", "current": current,
            "source_id": "", "page_numbers": [], "provenance": {}}


@pytest.fixture
def mini(cfg, onto, tmp_path):
    """A four-standard world with real indexes and an in-memory graph."""
    from aec_agent.config import write_jsonl
    from aec_agent.graph.memory import MemoryGraph
    from aec_agent.pipeline.graph import build
    from aec_agent.retrieval import bm25, index_text
    rule = onto.norm["title"]
    rows = [
        chunk("c1", "KDS 27 30 00 터널 지보재", "3.2.2", "숏크리트의 재령 28일 압축강도는 21 MPa 이상이어야 한다. 시험은 KCS 14 20 10 (2.3)에 따른다.", "KDS 27 30 00"),
        chunk("c2", "KCS 14 20 10 일반콘크리트", "2.3", "압축강도 시험은 3회 이상 실시한다.", "KCS 14 20 10"),
        chunk("c3", "KDS 27 30 00 터널 지보재(구판)", "3.2.2", "숏크리트의 재령 28일 압축강도는 18 MPa 이상이어야 한다.", "KDS 27 30 00", current=False),
        chunk("c4", rule, "제19조", "제19조(평면곡선 반지름) 차도의 평면곡선 반지름은 다음 표의 길이 이상으로 한다."),
        chunk("c5", rule, "제25조", "제25조(종단경사) 차도의 종단경사는 다음 표의 비율 이하로 해야 한다."),
        chunk("c6", "KCS 44 50 05 아스팔트", "3.1", "다짐은 KDS 99 99 99 에 따른다.", "KCS 44 50 05"),
    ]
    docs = {r["doc_id"]: {"doc_id": r["doc_id"], "title": r["title"], "code": r["code"], "published": r["published"],
                          "current": r["current"], "origin": "collected", "url": "", "replaces": [],
                          "superseded_by": "" if r["current"] else r["code"]} for r in rows}
    write_jsonl(tmp_path / "corpus" / "chunks.jsonl", rows)
    (tmp_path / "index").mkdir()
    bm25.build([index_text(r) for r in rows], tmp_path / "index")
    g = MemoryGraph()
    g.load(*build(rows, list(docs.values()), onto))
    c = cfg.override({"paths.output": str(tmp_path), "retrieval.strategy": "bm25"})
    return c, g
