"""Fill the graph database from the exported nodes and edges."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aec_agent.config import load, read_jsonl  # noqa: E402
from aec_agent.graph import GRAPHS  # noqa: E402

cfg = load(agent=os.environ.get("AEC_AGENT") or None)
folder = cfg.path("output") / "graph"
for attempt in range(30):
    try:
        store = GRAPHS.create(cfg.at("graph.backend"), cfg["graph"])
        store.load(read_jsonl(folder / "nodes.jsonl"), read_jsonl(folder / "edges.jsonl"))
        print("graph:", store.stats(), flush=True)
        break
    except Exception as e:
        if attempt == 29:
            raise
        print("graph database not ready:", type(e).__name__, flush=True)
        time.sleep(1)
