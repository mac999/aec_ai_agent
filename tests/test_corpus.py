"""Source details written by the generator must survive the conversion."""
import json

from aec_agent.config import read_jsonl, write_jsonl
from aec_agent.pipeline.corpus import Corpus


def test_source_fields_are_carried_over(cfg, tmp_path):
    prov = {"source_name": "a.pdf", "issuing_body": "국토교통부", "document_no": "제1호", "effective_date": None,
            "revision_label": "개정", "edition_year": None}
    folder = tmp_path / "v054" / "01_design_standards_kds" / "도로 지침"
    write_jsonl(folder / "rag_corpus.jsonl", [{"id": "rag_0", "text": "본문 하나", "page_numbers": [3, 4], "provenance": prov}])
    write_jsonl(folder / "dapt_training_data.jsonl", [
        {"id": "dapt_0", "text": "본문 하나", "source_name": "a.pdf", "page_range": "168"},
        {"id": "dapt_1", "text": "본문 둘", "source_name": "a.pdf", "source_org": "국토교통부", "page_range": "168"}])
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "catalog.json").write_text(json.dumps([]))
    Corpus(cfg.override({"paths.output": str(tmp_path), "paths.docs": str(tmp_path / "docs"), "paths.v054": str(tmp_path / "v054")})).run()
    one, two = read_jsonl(tmp_path / "corpus" / "chunks.jsonl")
    assert (one["source_id"], one["page_numbers"], one["provenance"]) == ("rag_0", [3, 4], prov)
    # a DAPT page_range can be the page count, so it is kept but never presented as a page
    assert two["source_id"] == "dapt_1" and two["page_numbers"] == [] and two["provenance"]["page_range"] == "168"
