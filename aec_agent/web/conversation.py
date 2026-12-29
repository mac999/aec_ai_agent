"""One question from the page: translate if needed, run the agent, report as it goes."""
from __future__ import annotations

import json
import logging
import queue
import threading
import time

from ..config import Config
from .language import LocalizedChat, answer_in, to_korean

log = logging.getLogger("aec")
CONTEXT = {"facts", "checks", "asks", "expecting"}


def read_context(raw) -> dict:
    """What the page sent back from the last answer, or nothing when it is not that."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) and CONTEXT <= raw.keys() else {}


class Conversation:
    def __init__(self, cfg: Config, agent, packs: dict, linked):
        self.view, self.agent, self.packs, self.linked = cfg["web"], agent, packs, linked
        self.chat, agent.llm = agent.llm, LocalizedChat(agent.llm)

    def events(self, question: str, images: list[bytes], context: dict, lang: str):
        """(kind, data) pairs until the answer is finished. (None, None) means nothing new yet."""
        pack = self.packs.get(lang, self.packs[self.view["language"]])
        box: queue.Queue = queue.Queue()
        threading.Thread(target=self._work, args=(question or self.view["photo_question"], images, context, pack, box), daemon=True).start()
        while True:
            try:
                item = box.get(timeout=self.view["limits"]["keep_alive_seconds"])
            except queue.Empty:
                yield None, None
                continue
            if item is None:
                return
            yield item

    def _work(self, question, images, context, pack, box):
        def put(kind, data):
            if kind == "sources":
                data = self.linked(data)
            box.put((kind, data))
        try:
            t0, asked = time.time(), to_korean(self.chat, pack, question)
            spent = round(time.time() - t0, 2)
            if asked != question:
                put("step", {"step": "translate", "status": "done", "detail": asked, "seconds": spent})
            answer_in(pack)
            out = self.agent.run(asked, context, put, images, "web")
            out["perf"]["seconds"] = round(out["perf"]["seconds"] + spent, 3)
            put("done", {**out, "sources": self.linked(out["sources"])})
        except Exception:
            log.exception("question failed")
            put("error", {"message": "error.answer"})
        box.put(None)
