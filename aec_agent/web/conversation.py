"""One question from the page: translate, write in what earlier turns said, run the agent, report as it goes."""
from __future__ import annotations

import json
import logging
import queue
import threading
import time

from ..config import Config
from ..vision import as_text
from .followup import spell_out, standalone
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
        profile = cfg["profile"]
        self.subject, self.shorthand = profile["prompts"]["subject"], profile.get("vocabulary", {}).get("shorthand", [])
        self.chat, agent.llm = agent.llm, LocalizedChat(agent.llm)

    def events(self, question: str, images: list[bytes], context: dict, lang: str, history: list[dict] = ()):
        """(kind, data) pairs until the answer is finished. (None, None) means nothing new yet."""
        pack = self.packs.get(lang, self.packs[self.view["language"]])
        box: queue.Queue = queue.Queue()
        threading.Thread(target=self._work, args=(question or self.view["photo_question"], images, context, history, pack, box), daemon=True).start()
        while True:
            try:
                item = box.get(timeout=self.view["limits"]["keep_alive_seconds"])
            except queue.Empty:
                yield None, None
                continue
            if item is None:
                return
            yield item

    def _work(self, question, images, context, history, pack, box):
        def put(kind, data):
            if kind == "sources":
                data = self.linked(data)
            box.put((kind, data))
        try:
            t0, asked = time.time(), question
            for step, prepare in (("translate", lambda q: to_korean(self.chat, pack, q)),
                                  ("context", lambda q: standalone(self.chat, self.subject, history, spell_out(q, self.shorthand)))):
                t1, before = time.time(), asked
                asked = prepare(before)
                if asked != before:
                    put("step", {"step": step, "status": "done", "detail": asked, "seconds": round(time.time() - t1, 2)})
            spent = round(time.time() - t0, 2)
            answer_in(pack)
            out = self.agent.run(asked, context, put, images, "web")
            out["perf"]["seconds"] = round(out["perf"]["seconds"] + spent, 3)
            seen = f"\n[사진 판독] {as_text(out['reading'])}" if out["reading"].get("ok") else ""
            put("done", {**out, "sources": self.linked(out["sources"]), "turn": {"question": asked + seen, "answer": out["answer"]}})
        except Exception:
            log.exception("question failed")
            put("error", {"message": "error.answer"})
        box.put(None)
