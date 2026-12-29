"""Chat and embedding clients. A backend is one small class."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from abc import ABC, abstractmethod

import numpy as np
import requests

from .telemetry import record_call

_slots: dict[str, threading.BoundedSemaphore] = {}
_slots_lock = threading.Lock()
THINK = re.compile(r"<think>.*?</think>", re.S)


class ChatModel(ABC):
    def __init__(self, cfg: dict):
        self.cfg = cfg
        # One limit per server for the whole process, however many agents use it.
        with _slots_lock:
            self.slot = _slots.setdefault(cfg["base_url"], threading.BoundedSemaphore(cfg.get("max_concurrent", 4)))

    @abstractmethod
    def _stream(self, messages: list[dict], json_mode: bool, c: dict, usage: dict):
        """Yield text pieces and fill `usage`. A message may carry `images` (base64 JPEG)."""

    def stream(self, messages: list[dict], json_mode: bool = False, **over):
        """Yield text pieces, and log how long the call took."""
        c, usage, t0, first = {**self.cfg, **over}, {}, time.time(), None
        try:
            with self.slot:
                for piece in self._stream(messages, json_mode, c, usage):
                    first = first or time.time() - t0
                    yield piece
        finally:
            record_call(kind="vision" if any(m.get("images") for m in messages) else "json" if json_mode else "text",
                        model=c["model"], seconds=round(time.time() - t0, 3), first_token=first and round(first, 3), **usage)

    def chat(self, messages, **kw) -> str:
        return THINK.sub("", "".join(self.stream(messages, **kw))).strip()

    def json(self, messages, **kw) -> dict:
        text = self.chat(messages, json_mode=True, **kw)
        m = re.search(r"\{.*\}", text, re.S)
        try:
            out = json.loads(m[0]) if m else {}
        except json.JSONDecodeError:
            out = {}
        return out if isinstance(out, dict) else {}


class OpenAIChat(ChatModel):
    """vLLM, llama-server, OpenAI, or any compatible endpoint."""

    @staticmethod
    def _message(m: dict) -> dict:
        if not m.get("images"):
            return m
        parts = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in m["images"]]
        return {"role": m["role"], "content": [*parts, {"type": "text", "text": m["content"]}]}

    def _stream(self, messages, json_mode, c, usage):
        body = {"model": c["model"], "messages": [self._message(m) for m in messages], "stream": True,
                "stream_options": {"include_usage": True}, "max_tokens": c["max_tokens"], "temperature": c["temperature"], **c.get("extra_body", {})}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        key = os.environ.get(c.get("api_key_env") or "", "")
        with requests.post(c["base_url"].rstrip("/") + "/chat/completions", json=body, stream=True,
                           timeout=c["timeout"], headers={"Authorization": f"Bearer {key}"} if key else {}) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line.startswith(b"data: ") and line != b"data: [DONE]":
                    event = json.loads(line[6:])
                    if u := event.get("usage"):
                        usage.update(input_tokens=u.get("prompt_tokens"), output_tokens=u.get("completion_tokens"))
                    choices = event.get("choices")
                    piece = choices and choices[0]["delta"].get("content")
                    if piece:
                        yield piece


class OllamaChat(ChatModel):
    def _stream(self, messages, json_mode, c, usage):
        body = {"model": c["model"], "messages": messages, "stream": True, "think": c.get("think", False),
                "options": {"temperature": c["temperature"], "num_predict": c["max_tokens"], "num_ctx": c.get("num_ctx", 16384)}}
        if json_mode:
            body["format"] = "json"
        with requests.post(c["base_url"].rstrip("/") + "/api/chat", json=body, stream=True, timeout=c["timeout"]) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event.get("done"):
                    usage.update(input_tokens=event.get("prompt_eval_count"), output_tokens=event.get("eval_count"))
                if piece := event.get("message", {}).get("content"):
                    yield piece


BACKENDS = {"openai": OpenAIChat, "ollama": OllamaChat}


def make_chat(cfg: dict) -> ChatModel:
    return BACKENDS[cfg["backend"]](cfg)


def embed(texts: list[str], cfg: dict, batch: int = 32, progress=None) -> np.ndarray:
    """Unit-length vectors from an Ollama embedding model."""
    out = []
    for i in range(0, len(texts), batch):
        r = requests.post(cfg["embed_url"].rstrip("/") + "/api/embed", timeout=300,
                          json={"model": cfg["embed_model"], "input": texts[i:i + batch], "truncate": True})
        r.raise_for_status()
        out += r.json()["embeddings"]
        if progress and i // batch % 50 == 0:
            progress(i, len(texts))
    m = np.asarray(out, dtype=np.float32)
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
