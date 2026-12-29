import csv
import json

import numpy as np

from aec_agent.config import read_jsonl, write_jsonl
from aec_agent.exporters import EXPORTERS


def test_benchmark_documents_never_reach_training(cfg, tmp_path):
    uc = tmp_path / "uc"
    uc.mkdir()
    (uc / "u.json").write_text(json.dumps({"id": "u", "title": "", "builder": "x", "grader": "numeric"}))
    write_jsonl(tmp_path / "keys" / "u.jsonl", [{"doc": "KDS 11 70 05 쌓기깎기", "code": "KDS 11 70 05"}])
    data = tmp_path / "synthetic" / "data" / "x"
    for name in ("KDS 11 70 05 쌓기깎기", "KDS 11 70 05 (구판)", "A", "B", "C"):
        write_jsonl(data / name / "star_training_data.jsonl",
                    [{"doc_id": name, "task_type": t, "instruction": "q", "input": {}, "output": {"answer": "a"}} for t in ("qa", "refusal")])
    c = cfg.override({"paths.output": str(tmp_path), "paths.answer_keys": str(tmp_path / "keys"), "usecases": str(uc)})
    spec = {"type": "finetune", "valid_share": 0.05, "exclude_benchmark_docs": True, "exclude_tasks": ["refusal"]}
    n = EXPORTERS.create("finetune", c, spec).export()
    d = tmp_path / "datasets" / "finetune"
    rows = {s: {r["doc_id"] for r in read_jsonl(d / f"{s}_star.jsonl")} for s in ("train", "valid")}
    assert n["train_star"] == 2 and n["valid_star"] == 1 and rows["train"] | rows["valid"] == {"A", "B", "C"}
    assert not rows["train"] & rows["valid"]


def test_search_vector_and_graph_exports_hold_current_text_only(mini):
    cfg, graph = mini
    out = cfg.path("output")
    rows = read_jsonl(out / "corpus" / "chunks.jsonl")
    np.save(out / "index" / "vectors.npy", np.eye(len(rows), 8, dtype=np.float32))
    write_jsonl(out / "graph" / "nodes.jsonl", graph.nodes.values())
    write_jsonl(out / "graph" / "edges.jsonl", [e for es in graph.out.values() for e in es])
    for spec in ({"type": "rag"}, {"type": "vector", "format": "npy"}, {"type": "graph"}):
        EXPORTERS.create(spec["type"], cfg, spec).export()
    d = out / "datasets"
    texts = [r["title"] for r in read_jsonl(d / "rag" / "passages.jsonl")]
    assert len(texts) == len(rows) - 1 and not any("구판" in t for t in texts)
    assert len(np.load(d / "vector" / "vectors.npy")) == len(read_jsonl(d / "vector" / "payload.jsonl")) == len(texts)
    with open(d / "graph" / "edge_Clause_REFERS_TO_Clause.csv", encoding="utf-8") as f:
        assert list(csv.DictReader(f))
