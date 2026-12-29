import json
import zipfile

import pytest

from aec_agent.adapters.hwpx import write_hwpx
from aec_agent.adapters.tools import GeneratorTool, KcbenchTool
from aec_agent.collectors import COLLECTORS, Collector, safe_name
from aec_agent.exporters import EXPORTERS
from aec_agent.graph import GRAPHS
from aec_agent.pipeline import STAGES, Pipeline, Stage
from aec_agent.pipeline.prepare import clean_title, unzip
from aec_agent.retrieval import RETRIEVERS
from aec_agent.usecases import BUILDERS, load_usecases


def test_every_configured_part_exists(cfg):
    assert set(Pipeline.ORDER) == set(STAGES.names())
    assert cfg.at("graph.backend") in GRAPHS.names() and cfg.at("retrieval.strategy") in RETRIEVERS.names()
    assert {d["type"] for d in cfg["datasets"]} <= set(EXPORTERS.names())
    assert {s["type"] for s in json.loads(open(cfg["sources"], encoding="utf-8").read())} <= set(COLLECTORS.names())
    assert {s["builder"] for s in load_usecases(cfg)} <= set(BUILDERS.names())
    known = {s["id"] for s in load_usecases(cfg)}
    for s in cfg.at("evaluation.systems").values():
        cfg.override(s["set"])           # raises on a misspelt key
        assert set(s.get("only", [])) <= known


def test_stages_run_after_what_they_need(cfg):
    for i, n in enumerate(Pipeline.ORDER):
        assert all(Pipeline.ORDER.index(x) < i for x in STAGES.create(n, cfg).needs), n


def test_tools_write_only_inside_this_project(cfg):
    out, gen, kb = cfg.path("output"), GeneratorTool(cfg).config(), KcbenchTool(cfg).cfg
    assert str(out) in gen["output_dir"] and str(out) in kb["out_dir"]
    for ours in (gen["output_dir"], kb["out_dir"]):
        for name in ("gen_tool", "kcbench", "v054"):
            assert not ours.startswith(str(cfg.path(name)))


def test_unknown_setting_is_refused(cfg):
    with pytest.raises(KeyError):
        cfg.override({"retrieval.stratgy": "bm25"})
    assert cfg.override({"retrieval.top_k": 1})["retrieval"]["top_k"] == 1 != cfg["retrieval"]["top_k"]


def test_stage_is_skipped_until_settings_change(cfg, tmp_path, monkeypatch):
    runs = []

    class Demo(Stage):
        settings = ("retrieval",)

        def outputs(self):
            return [self.out / "x"]

        def run(self):
            runs.append(1)
            self.outputs()[0].write_text("1")
            return {}
    monkeypatch.setitem(STAGES._items, "demo", Demo)
    c = cfg.override({"paths.output": str(tmp_path)})
    Pipeline(c).run(["demo"])
    Pipeline(c).run(["demo"])
    assert len(runs) == 1
    Pipeline(c.override({"retrieval.top_k": 3})).run(["demo"])
    assert len(runs) == 2


def test_archive_paths_cannot_escape(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        z.writestr("../../evil.pdf", b"x")
        z.writestr("skip.exe", b"x")
    got = list(unzip(tmp_path / "a.zip", tmp_path / "out"))
    assert [p.relative_to(tmp_path).as_posix() for p in got] == ["out/evil.pdf"]
    assert safe_name("../a/b:c.pdf") == "b_c.pdf"


@pytest.mark.parametrize("raw,title,code", [
    ("01. (전문최종) KDS 27 10 05 터널 설계 개요.hwp", "KDS 27 10 05 터널 설계 개요", "KDS 27 10 05"),
    ("KDS 11 70 05 쌓기깎기_(25. 12.).hwp", "KDS 11 70 05 쌓기깎기", "KDS 11 70 05"),
    ("KDS_24_14_21_콘크리트교_설계기준(한계상태설계법).hwpx", "KDS 24 14 21 콘크리트교 설계기준(한계상태설계법)", "KDS 24 14 21")])
def test_titles(raw, title, code):
    assert clean_title(raw) == (title, code)


def test_hwpx_round_trip_through_the_generator(cfg, tmp_path):
    write_hwpx(tmp_path / "a.hwpx", ["제1조(목적) <기준> & 값", [["속도", "반지름"], ["80", "280"]]])
    assert GeneratorTool(cfg).read_hwpx(tmp_path / "a.hwpx") == ["제1조(목적) <기준> & 값", "속도 | 반지름\n80 | 280"]


def test_collector_runs_once(tmp_path):
    n = []

    class Once(Collector):
        def fetch(self):
            n.append(1)
            return [self.save("a.txt", b"1", "u")]
    for _ in range(2):
        Once({"id": "s"}, tmp_path).run()
    assert len(n) == 1


def test_collected_source_without_key_says_so(tmp_path, monkeypatch):
    monkeypatch.delenv("KCSC_API_KEY", raising=False)
    with pytest.raises(PermissionError, match="KCSC_API_KEY"):
        COLLECTORS.create("kcsc", {"id": "k", "codes": []}, tmp_path).run()


def test_kcbench_leaves_its_repository_alone(cfg, tmp_path, monkeypatch):
    from aec_agent.adapters import tools
    repo = tmp_path / "kcbench"
    (repo / "benchmark" / "kcbench").mkdir(parents=True)
    c = cfg.override({"paths.kcbench": str(repo), "paths.output": str(tmp_path / "out")})
    seen = []
    monkeypatch.setattr(tools, "_run", lambda cmd, *a, **k: seen.append(cmd))
    KcbenchTool(c)("holdout")
    assert str(tmp_path / "out") in seen[0][seen[0].index("--mirror") + 1]
    monkeypatch.setattr(tools, "_run", lambda *a, **k: (repo / "stray.json").write_text("x"))
    with pytest.raises(RuntimeError, match="stray.json"):
        KcbenchTool(c)("tracks")
