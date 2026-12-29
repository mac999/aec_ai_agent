"""
Tests for hosted models: how a name is routed, what reaches the API, how the
judge panel mixes hosted and local models, and what screening takes out.

The API calls go through the real SDKs to a stub server on localhost, so a
parameter an SDK does not know fails here rather than on a paid run.
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from kcbench import evaluate, llm, screen_items
from kcbench.judges import family, panel_for

VERDICTS = {"bad": "broken", "vague": "ambiguous"}


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        srv = self.server
        srv.seen.append((self.path, body))
        if srv.status != 200:
            return self.reply(srv.status, {"type": "error", "error": {
                "type": "authentication_error", "message": "invalid key"}})
        if self.path.endswith("/embeddings"):
            return self.reply(200, {"object": "list", "model": "e", "data": [
                {"object": "embedding", "index": i, "embedding": [float(i), 1.0]}
                for i, _ in enumerate(body["input"])],
                "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        text = "답: 20분"
        if "format" in (body.get("output_config") or {}):
            asked = json.dumps(body["messages"], ensure_ascii=False)
            v = next((v for k, v in VERDICTS.items() if f"q-{k}" in asked), "ok")
            text = json.dumps({"verdict": v, "fixed_answer": "", "note": "n"})
        if "messages" in self.path:
            return self.reply(200, {
                "id": "m", "type": "message", "role": "assistant", "model": body["model"],
                "content": [{"type": "text", "text": text}], "stop_reason": srv.stop,
                "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        self.reply(200, {"id": "c", "object": "chat.completion", "created": 0,
                         "model": body["model"], "choices": [{
                             "index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": text}}]})

    def reply(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture()
def server():
    srv = HTTPServer(("127.0.0.1", 0), Stub)
    srv.seen, srv.status, srv.stop = [], 200, "end_turn"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


@pytest.fixture()
def cfg(tmp_path, server, monkeypatch):
    for k in llm.ENV_KEYS.values():
        monkeypatch.delenv(k, raising=False)
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({"anthropic_api_key": "a", "openai_api_key": "o"}))
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
    llm._CLIENTS.clear()
    return {"out_dir": tmp_path,
            "eval": {"ollama_base_url": "http://127.0.0.1:9", "request_timeout": 10,
                     "temperature": 0.0, "num_predict": 1, "num_ctx": 1, "repeats": 1,
                     "numeric_tolerance": 0.02},
            "providers": {"secrets_file": str(secrets), "anthropic": {"base_url": url},
                          "openai": {"base_url": url + "/v1"}}}


def test_only_a_prefix_makes_a_model_hosted():
    assert llm.split_model("anthropic:claude-opus-5-5") == ("anthropic", "claude-opus-5-5")
    assert llm.split_model("openai:ft:gpt-5:org") == ("openai", "ft:gpt-5:org")
    for tag in ("qwen3:8b", "gpt-oss:20b", "hf.co/x/claude-distill:q4", "anthropic"):
        assert llm.split_model(tag) == ("ollama", tag)


@pytest.mark.parametrize("model", ["anthropic:claude-opus-5-5", "openai:gpt-5"])
def test_generate_reaches_the_api_without_a_temperature(cfg, server, model):
    pytest.importorskip(model.split(":")[0])
    png = "iVBORw0KGgo="
    assert evaluate.generate(cfg, model, "질문", [png], temperature=0.7) == "답: 20분"
    path, body = server.seen[-1]
    assert body["model"] == model.split(":", 1)[1]
    assert "temperature" not in body
    assert "image/png" in json.dumps(body)


def test_a_refusal_is_not_a_reply(cfg, server):
    pytest.importorskip("anthropic")
    server.stop = "refusal"
    with pytest.raises(llm.DeclinedError):
        evaluate.generate(cfg, "anthropic:claude-opus-5-5", "q")


@pytest.mark.parametrize("model", ["anthropic:claude-opus-5-5", "openai:gpt-5"])
def test_a_rejected_key_stops_the_run_and_says_where_it_is_read(cfg, server, model):
    pytest.importorskip(model.split(":")[0])
    server.status = 401
    with pytest.raises(SystemExit, match="_api_key"):
        evaluate.generate(cfg, model, "q")


def test_openai_embeddings(cfg):
    pytest.importorskip("openai")
    from kcbench.rag_baseline import embed
    assert embed(cfg, "openai:text-embedding-3-large", ["a", "b"]) == [[0.0, 1.0], [1.0, 1.0]]
    with pytest.raises(SystemExit):
        embed(cfg, "anthropic:x", ["a"])


def test_family_of_a_hosted_model_is_its_lineage_not_its_vendor():
    assert family("anthropic:claude-opus-5-5") == "claude"
    assert family("openai:gpt-5") == family("openai:o3") == "gpt"
    assert family("openai:Qwen/Qwen3-8B") == family("qwen3:8b") == "qwen"


def test_panel_of_hosted_judges_needs_a_key_but_no_ollama(cfg):
    pool = ["anthropic:claude-opus-5-5", "openai:gpt-5", "gemma2:9b"]
    cfg["judges"] = {"candidates": pool}
    have = llm.available_models(cfg, pool)
    assert panel_for("qwen3:8b", have, cfg=cfg) == pool[:2]
    assert panel_for("anthropic:claude-sonnet-5-5", have, cfg=cfg) == ["openai:gpt-5"]
    cfg["providers"]["secrets_file"] = "/nonexistent"
    assert llm.available_models(cfg, pool) == []


# ── screening ────────────────────────────────────────────────────────────

def item(i, **kw):
    return {"id": i, "question_ko": f"q-{i}", "answer": "1 m", "eval_type": "numeric",
            "context": "c", "doc": "d", **kw}


@pytest.fixture()
def screen(cfg, server, tmp_path, monkeypatch):
    pytest.importorskip("anthropic")
    out = tmp_path / "gt"
    out.mkdir()
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({
        "out_dir": str(out), "auto_review": {"secrets_file": cfg["providers"]["secrets_file"],
                                             "anthropic": {"fallbacks": ""}}}))

    def run(*flags):
        monkeypatch.setattr(sys, "argv", ["screen", "-c", str(conf), "--tracks", "sft", *flags])
        return screen_items.main()

    def write(*rows):
        (out / "track2_sft.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def ids(name="track2_sft.jsonl"):
        return [json.loads(x)["id"] for x in (out / name).read_text().splitlines()]

    run.out, run.write, run.ids = out, write, ids
    return run


def test_screen_changes_a_track_only_with_apply(screen):
    screen.write(item("good"), item("bad"), item("vague"))
    assert screen() == 0
    assert screen.ids() == ["good", "bad", "vague"]
    assert screen("--apply") == 0
    assert screen.ids() == ["good"]
    assert screen.ids("ai_screen_dropped.jsonl") == ["bad", "vague"]


def test_screen_pays_once_per_item_and_again_when_it_changes(screen, server):
    screen.write(item("good"), item("bad"))
    screen()
    n = len(server.seen)
    screen()
    assert len(server.seen) == n
    screen.write(item("good", context="changed"), item("bad"))
    screen()
    assert len(server.seen) == n + 1


def test_two_wordings_under_one_id_are_judged_apart(screen):
    """uc6_verdict and uc6_verdict_v2 share ids."""
    screen.write(item("x", question_ko="q-bad"), item("x", question_ko="q-good"))
    screen("--apply")
    kept = (screen.out / "track2_sft.jsonl").read_text()
    assert "q-good" in kept and "q-bad" not in kept


def test_an_expert_verdict_overrides_the_model(screen, server):
    (screen.out / "reviews.json").write_text(json.dumps({"items": {"bad": {"verdict": "ok"}}}))
    screen.write(item("bad"), item("vague"))
    screen("--apply")
    assert screen.ids() == ["bad"]
    assert len(server.seen) == 1


def test_image_items_are_kept_unjudged(screen, server):
    screen.write(item("bad", context=""))
    assert screen("--apply") == 0
    assert screen.ids() == ["bad"] and not server.seen


def test_a_key_problem_leaves_the_track_alone(screen, server):
    server.status = 401
    screen.write(item("bad"))
    with pytest.raises(SystemExit):
        screen("--apply")
    assert screen.ids() == ["bad"]
