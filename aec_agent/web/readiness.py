"""Whether the models answer yet. A server that has just started may still be loading them."""
from __future__ import annotations

import threading
import time

from ..llm import embed


class Readiness:
    def __init__(self, cfg, llm):
        self.cfg, self.llm, self.opt = cfg, llm, cfg.at("web.readiness")
        self.ready, self.detail, self.since = False, "starting", time.time()
        if self.opt["probe"]:
            threading.Thread(target=self._wait, daemon=True).start()
        else:
            self.ready, self.detail = True, "not probed"

    def _probe(self) -> None:
        "".join(self.llm.stream([{"role": "user", "content": "1"}], max_tokens=1))
        if self.cfg.at("retrieval.strategy") != "bm25":
            embed(["1"], self.cfg["retrieval"])

    def _wait(self) -> None:
        while not self.ready:
            try:
                self._probe()
                self.ready, self.detail = True, "ready"
            except Exception as e:
                self.detail = type(e).__name__
                time.sleep(self.opt["interval_seconds"])

    def state(self) -> dict:
        return {"ready": self.ready, "detail": self.detail, "waited": round(time.time() - self.since)}
