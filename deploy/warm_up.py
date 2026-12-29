"""Load each model with the settings the agent uses, so the first visitor does not wait for it."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aec_agent.config import load  # noqa: E402
from aec_agent.llm import embed, make_chat  # noqa: E402

cfg = load(agent=os.environ.get("AEC_AGENT") or None)
for name, call in (("embedding", lambda: embed(["준비"], cfg["retrieval"])),
                   ("answers", lambda: make_chat({**cfg["llm"], "timeout": 900}).chat([{"role": "user", "content": "준비"}], max_tokens=8)),
                   ("photos", lambda: make_chat({**cfg["vision"], "timeout": 900}).chat([{"role": "user", "content": "준비"}], max_tokens=8))):
    t0 = time.time()
    call()
    print(f"{name}: loaded in {time.time() - t0:.0f}s", flush=True)
