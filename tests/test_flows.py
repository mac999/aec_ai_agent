"""Pipeline flows: what may be saved, what runs, and that a flow never writes into the main results."""
import json
import os
import subprocess
import sys
import time

import pytest

from aec_agent.agent import build_agent
from aec_agent.config import ROOT
from aec_agent.flows import DEFAULT, FlowError, Flows
from aec_agent.flows import runner as running
from aec_agent.flows.runner import Runner, RunRecord, execute, write_state
from aec_agent.pipeline import STAGES, Pipeline
from aec_agent.web.app import create_app


@pytest.fixture
def flows(cfg, tmp_path):
    (tmp_path / "flows").mkdir()
    (tmp_path / "flows" / "default.json").write_text((ROOT / "config/flows/default.json").read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "out"
    (out / "corpus").mkdir(parents=True)
    (out / "corpus" / "chunks.jsonl").write_text("{}\n")
    (out / "corpus" / "documents.json").write_text("[]")
    (out / "state.json").write_text("{}")
    return Flows(cfg.override({"paths.output": str(out), "flows.folder": str(tmp_path / "flows")}))


def one(stage, **settings):
    return {"stages": {stage: {"pos": [0, 0], "settings": {k.replace("__", "."): v for k, v in settings.items()}}}, "links": []}


def test_default_flow_is_the_pipeline(flows):
    f = flows.load(DEFAULT)
    assert flows.problems(f) == [] and flows.order(f) == list(Pipeline.ORDER)
    c = flows.config(DEFAULT)
    assert {k: v for k, v in c.items() if k not in ("flow", "flow_base")} == dict(flows.cfg)


def test_every_setting_exists_belongs_to_one_stage_and_has_a_name(flows):
    keys = [f["key"] for fs in flows.fields.values() for f in fs]
    assert len(keys) == len(set(keys)) and set(flows.fields) <= set(Pipeline.ORDER)
    text = {n: json.loads((ROOT / f"aec_agent/web/i18n/{n}.json").read_text(encoding="utf-8"))["text"] for n in ("ko", "en")}
    for c in flows.catalog():
        for f in c["fields"]:
            assert f["value"] is not None, f["key"]
            assert flows._value(c["stage"], f["key"], f["value"]) == f["value"]
            assert all("set." + f["key"] in t for t in text.values())
        assert all("flow.about." + c["stage"] in t for t in text.values())


@pytest.mark.parametrize("flow,code", [
    ([], "flow.format"), ({"stages": []}, "flow.format"), ({"stages": {"corpus": 3}}, "flow.format"),
    ({"stages": {"shell": {}}}, "flow.stage"),
    ({"stages": {"corpus": {"pos": [float("inf"), 0]}}}, "flow.format"),
    ({"stages": {"corpus": {}, "index": {}}, "links": [["index", "corpus"]]}, "flow.link"),
    (one("corpus", paths__output="/tmp/x"), "flow.key"), (one("corpus", llm__base_url="http://x"), "flow.key"),
    (one("index", corpus__max_chars=500), "flow.key"),
    (one("corpus", corpus__max_chars=10**9), "flow.value"), (one("corpus", corpus__max_chars="700"), "flow.value"),
    (one("corpus", corpus__max_chars=True), "flow.value"), (one("index", retrieval__embed_model="other"), "flow.value"),
    (one("datasets", datasets=[]), "flow.value"), (one("datasets", datasets=["x"]), "flow.value")])
def test_what_is_not_a_flow_is_refused(flows, flow, code):
    with pytest.raises(FlowError) as e:
        flows.clean(flow)
    assert e.value.code == code


@pytest.mark.parametrize("name", ["", "../x", "a/b", "a.b", "x" * 41, None])
def test_names_never_become_paths(flows, name):
    for act in (flows.load, flows.delete, lambda n: flows.save(n, one("corpus"))):
        with pytest.raises(FlowError):
            act(name)
    with pytest.raises(FlowError):
        flows.save(DEFAULT, one("corpus"))


def test_settings_reach_the_stage_and_only_this_flow(flows):
    f = {"stages": {**one("corpus", corpus__max_chars=700)["stages"],
                    **one("datasets", **{"datasets": ["finetune", "rag"], "datasets.finetune.valid_share": .2})["stages"],
                    **one("evaluate", evaluation__systems=["rag_bm25", "agent"])["stages"]}, "links": []}
    flows.save("짧은_조각", f)
    c = flows.config("짧은_조각")
    assert c.at("corpus.max_chars") == 700 and [d["type"] for d in c["datasets"]] == ["finetune", "rag"]
    assert c["datasets"][0]["valid_share"] == .2 and set(c.at("evaluation.systems")) == {"rag_bm25", "agent"}
    assert c.path("output") == flows.cfg.path("output") / "flows" / "짧은_조각" and c.at("graph.name") != flows.cfg.at("graph.name")
    assert flows.cfg.at("corpus.max_chars") == 900 and len(flows.cfg["datasets"]) == 4
    assert Flows(c).cfg.at("corpus.max_chars") == 900              # opened from inside a flow, still the project's own


def test_problems_name_the_missing_link_or_result(flows):
    f = flows.load(DEFAULT)
    f["links"].remove(["corpus", "index"])
    assert flows.problems(f) == [{"code": "flow.need", "stage": "index", "need": "corpus"}]
    assert flows.problems(one("index")) == []                      # its input is there from an earlier run
    assert [p["need"] for p in flows.problems(one("datasets")) if p["code"] == "flow.need_output"][:1] == ["synthesize"]
    assert flows.problems(one("evaluate", evaluation__systems=["agent"]))[-1]["code"] == "flow.baseline"
    assert flows.problems({"stages": {}, "links": []}) == [{"code": "flow.empty"}]


@pytest.fixture
def stub(monkeypatch):
    """The corpus stage replaced by one that notes the setting it ran with."""
    class Stub(STAGES.get("corpus")):
        def run(self):
            print("한국어 로그", flush=True)
            if self.cfg.at("corpus.max_chars") == 666:
                raise RuntimeError("broken on purpose")
            self.outputs()[0].write_text(str(self.cfg.at("corpus.max_chars")))
            return {"chunks": 1}
    monkeypatch.setitem(STAGES._items, "corpus", Stub)
    monkeypatch.setattr(running.signal, "signal", lambda *a: None)


def record(folder, *stages):
    folder.mkdir(parents=True)
    write_state(folder, {"id": folder.name, "flow": "t", "status": "running", "error": "", "started": time.time(), "finished": None,
                         "stages": {s: {"status": "waiting"} for s in stages}})
    return folder


def test_a_flow_runs_in_its_own_folder(flows, stub, tmp_path):
    flows.save("t", one("corpus", corpus__max_chars=700))
    folder = record(tmp_path / "r1", "corpus")
    execute(flows, "t", folder=folder)
    state = json.loads((folder / "run.json").read_text())
    assert state["status"] == "done" and state["stages"]["corpus"]["status"] == "done" and state["stages"]["corpus"]["counts"] == {"chunks": 1}
    assert (flows.workspace("t") / "corpus" / "chunks.jsonl").read_text() == "700"
    assert (flows.cfg.path("output") / "corpus" / "chunks.jsonl").read_text() == "{}\n"
    execute(flows, "t", folder=record(tmp_path / "r2", "corpus"))
    assert json.loads((tmp_path / "r2" / "run.json").read_text())["stages"]["corpus"]["status"] == "skipped"
    assert flows.status("t", flows.load("t"))["corpus"]["status"] == "done"


def test_a_failure_is_reported(flows, stub, tmp_path):
    flows.save("t", one("corpus", corpus__max_chars=666))
    folder = record(tmp_path / "r", "corpus", "index")
    with pytest.raises(RuntimeError):
        execute(flows, "t", folder=folder)
    state = json.loads((folder / "run.json").read_text())
    assert state["status"] == "failed" and "broken on purpose" in state["error"]
    assert [x["status"] for x in state["stages"].values()] == ["failed", "stopped"]


def test_runner_watches_stops_and_allows_one_at_a_time(flows, monkeypatch):
    real = subprocess.Popen

    def sleeper(cmd, **kw):                # stands in for run.py; the run's id stays on its command line
        return real([sys.executable, "-c", "import sys,time;print('첫 줄',flush=True);time.sleep(60)", *cmd[2:]], **kw)
    monkeypatch.setattr(running.subprocess, "Popen", sleeper)
    r = Runner(flows)
    with pytest.raises(FlowError, match="flow.idle"):
        r.cancel()
    flows.save("t", one("corpus"))
    run = r.start("t")
    for _ in range(50):
        text, at = r.log(run["id"], 0)
        if text:
            break
        time.sleep(.05)
    assert text == "첫 줄\n" and r.log(run["id"], at) == ("", at) and r.log("../x", 0) == ("", 0)
    assert Runner(flows).latest()["status"] == "running"           # found again after a restart of the server
    with pytest.raises(FlowError, match="flow.busy"):
        r.start("t")
    r.cancel()
    pid = r.latest()["pid"]
    for _ in range(100):
        if not r._alive({"id": run["id"], "pid": pid}):
            break
        time.sleep(.05)
    RunRecord(r.root / run["id"]).finish("cancelled")              # what the real process does on its way out
    assert r.latest()["status"] == "cancelled" and r.latest()["stages"]["corpus"]["status"] == "stopped"


def test_a_run_that_vanished_is_not_shown_as_running(flows):
    r = Runner(flows)
    folder = record(r.root / "20260101-000000-aaaaaa", "corpus")
    (folder / "pid").write_text(str(os.getpid()))                  # alive, but another program
    state = json.loads((folder / "run.json").read_text())
    write_state(folder, {**state, "started": time.time() - 60})
    assert r.latest()["status"] == "failed"


def test_pages_and_the_switches_for_public_servers(flows, mini, fake_model):
    _, graph = mini
    base = mini[0].override({"flows.folder": str(flows.dir)})

    def client(**may):
        c = base.override({f"web.flow.{k}": v for k, v in may.items()})
        return create_app(c, build_agent(c, fake_model([]), graph)).test_client()
    c = client()
    assert c.get("/api/flows").json["flows"] == [DEFAULT]
    assert c.post("/api/flows/t/check", json=one("corpus")).status_code == 200 and c.get("/api/flows").json["flows"] == [DEFAULT]
    assert c.post("/api/flows/t", json=one("corpus")).json["status"]["corpus"]["status"] in ("done", "stale", "pending")
    assert c.get("/api/flows").json["flows"] == [DEFAULT, "t"]
    r = c.post("/api/flows/t", json=one("corpus", corpus__max_chars=1))
    assert (r.status_code, r.json["error"], r.json["info"]) == (400, "flow.value", {"key": "corpus.max_chars"})
    assert c.post("/api/flows/t", data="[1").status_code == 400
    assert c.post("/api/flow-runs", json={"name": "none"}).json["error"] == "flow.missing"
    assert c.post("/api/flow-runs", json={"name": "t"}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/flow-runs/stop").status_code == 409
    shut = client(edit=False, run=False)
    for url in ("/api/flows/t", "/api/flows/t/delete", "/api/flow-runs", "/api/flow-runs/stop"):
        assert shut.post(url, json=one("corpus")).json == {"error": "flow.locked"}, url
    assert shut.get("/api/flows/t").status_code == 200
    assert c.post("/api/flows/t/delete").status_code == 200 and c.get("/api/flows").json["flows"] == [DEFAULT]


def test_changed_generator_settings_do_not_reuse_old_output(cfg, tmp_path):
    from aec_agent.adapters.tools import GeneratorTool
    c = cfg.override({"paths.output": str(tmp_path)})
    data = tmp_path / "synthetic" / "data"
    data.mkdir(parents=True)
    (tmp_path / "synthetic" / "config.json").write_text(json.dumps(GeneratorTool(c).config()))
    STAGES.create("synthesize", c.override({"synthesis.parallel": 2}))._set_aside_other_recipe()
    assert data.exists()                                           # speed alone changes nothing in the output
    STAGES.create("synthesize", c.override({"synthesis.qa_per_chunk": 3}))._set_aside_other_recipe()
    assert not data.exists() and len(list(data.parent.glob("data.replaced-*"))) == 1
