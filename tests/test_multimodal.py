import io
import json

import pytest
from PIL import Image

from aec_agent.agent import build_agent
from aec_agent.telemetry import Meter, PerfLog, percentile, record_call, summarise
from aec_agent.vision import ImageError, as_text, load_images
from aec_agent.web.app import create_app

READING = {"kind": "표", "fields": [{"name": "설계속도", "value": "80", "unit": "km/h"}, {"name": "도로 구분", "value": "주간선도로", "unit": ""},
                                       {"name": "지형", "value": "평지", "unit": ""},
           {"name": "종단경사", "value": "6", "unit": "%"}], "scene": "", "unclear": ["우측 하단"]}


def picture(size=(3000, 1000), fmt="PNG", exif=None):
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, fmt, **({"exif": exif} if exif else {}))
    return out.getvalue()


def test_upload_is_bounded_and_stripped():
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    exif[0x0112] = 6                                  # stored sideways
    got = load_images(picture((3000, 1000), "JPEG", exif), 1400)
    im = Image.open(io.BytesIO(got[0]))
    assert im.size == (467, 1400) and not im.getexif() and b"SecretCamera" not in got[0]


def test_pdf_pages_become_pictures():
    import pymupdf
    d = pymupdf.open()
    for _ in range(5):
        d.new_page()
    assert len(load_images(d.tobytes(), 1000, 3)) == 3


@pytest.mark.parametrize("junk", [b"", b"hello", b"%PDF-broken", b"<svg xmlns='http://www.w3.org/2000/svg'/>"])
def test_unreadable_upload(junk):
    with pytest.raises(ImageError):
        load_images(junk, 1000)


def test_reading_becomes_a_sentence():
    assert as_text(READING) == "설계속도 80km/h, 도로 구분 주간선도로, 지형 평지, 종단경사 6%"


def test_values_in_a_photo_are_judged(mini, fake_model):
    cfg, graph = mini
    eye = fake_model([READING])
    r = build_agent(cfg, fake_model([]), graph, eye).run("이 표의 값이 맞아?", images=[b"x"])
    assert r["verdicts"][0]["verdict"] == "부적합" and r["reading"]["unclear"] == ["우측 하단"]
    assert eye.seen[0][1]["images"]


def test_photo_is_ignored_when_switched_off(mini, fake_model):
    cfg, graph = mini
    r = build_agent(cfg.override({"agent.use_vision": False}), fake_model([]), graph, fake_model([READING])).run("맞아?", images=[b"x"])
    assert r["verdicts"] == [] and r["reading"] == {}


@pytest.mark.parametrize("reply", [{}, {"fields": "x", "unclear": None}, {"fields": [1, {"name": "a"}]}])
def test_bad_reading_does_not_stop_the_answer(mini, fake_model, reply):
    cfg, graph = mini
    assert build_agent(cfg, fake_model([]), graph, fake_model([reply])).run("종단경사 기준", images=[b"x"])["answer"]


def test_web_upload(mini, fake_model):
    cfg, graph = mini
    c = create_app(cfg, build_agent(cfg, fake_model([]), graph, fake_model([READING]))).test_client()
    ok = c.post("/api/ask", data={"question": "", "context": "{}", "image": (io.BytesIO(picture()), "a.png")})
    assert "부적합" in ok.get_data(as_text=True)
    assert c.post("/api/ask", data={"question": "x", "image": (io.BytesIO(b"nope"), "a.png")}).status_code == 400


def test_request_is_logged_without_its_text(mini, fake_model):
    cfg, graph = mini
    agent = build_agent(cfg, fake_model([]), graph)
    agent.run("설계속도 80km/h 주간선도로 평지 종단경사 6%", source="web")
    row = PerfLog(cfg).read("requests")[-1]
    assert row["source"] == "web" and row["verdicts"] == {"부적합": 1} and "question" not in row
    assert set(row["steps"]) == {"look", "understand", "search", "check", "answer", "verify"} and row["first_token"] is not None
    loud = cfg.override({"logging.store_questions": True})
    build_agent(loud, fake_model([]), graph).run("비밀")
    assert PerfLog(loud).read("requests")[-1]["question"] == "비밀"


def test_failure_is_logged(mini, fake_model):
    cfg, graph = mini
    agent = build_agent(cfg, fake_model([]), graph)
    agent.finder.search = None
    with pytest.raises(TypeError):
        agent.run("x")
    assert PerfLog(cfg).read("requests")[-1]["error"] == "TypeError"


def test_calls_belong_to_their_own_request():
    with Meter() as a:
        record_call(kind="text", model="m", seconds=2.0, output_tokens=100)
        with Meter() as b:
            record_call(kind="text", model="m", seconds=1.0)
    record_call(kind="text", model="m", seconds=9)
    assert len(a.calls) == 1 and len(b.calls) == 1


def test_summary():
    rows = [{"error": "", "seconds": s, "first_token": s / 2, "steps": {"answer": s},
             "calls": [{"kind": "text", "model": "m", "seconds": 2, "output_tokens": 100, "input_tokens": 5}]} for s in (1, 2, 3)]
    s = summarise([*rows, {"error": "X", "seconds": 99, "steps": {}, "calls": []}])
    assert s["requests"] == 4 and s["errors"] == 1 and s["total"]["p50"] == 2 and s["total"]["max"] == 3
    assert s["models"][0]["tokens_per_second"] == 50 and percentile([], .5) is None and summarise([])["total"]["p50"] is None


@pytest.mark.parametrize("backend", ["openai", "ollama"])
def test_clients_send_pictures_and_report_tokens(monkeypatch, backend):
    from aec_agent import llm
    sent = {}
    lines = {"openai": [b'data: {"choices":[{"delta":{"content":"\\uc608"}}]}', b'data: {"choices":[],"usage":{"prompt_tokens":7,"completion_tokens":3}}', b"data: [DONE]"],
             "ollama": [b'{"message":{"content":"\\uc608"}}', b'{"done":true,"prompt_eval_count":7,"eval_count":3,"message":{"content":""}}']}[backend]

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_lines(self): return iter(lines)
    monkeypatch.setattr(llm.requests, "post", lambda url, json, **k: sent.update(json) or Reply())
    m = llm.make_chat({"backend": backend, "base_url": "http://x", "model": "m", "max_tokens": 5, "temperature": 0, "timeout": 1})
    with Meter() as meter:
        assert m.chat([{"role": "user", "content": "q", "images": ["QUJD"]}]) == "예"
    assert "QUJD" in json.dumps(sent)
    assert meter.calls[0]["output_tokens"] == 3 and meter.calls[0]["kind"] == "vision"
