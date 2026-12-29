#!/usr/bin/env bash
# Linux launcher. With no AEC_AGENT it runs the default profile (config/config.json with
# config/agents/road.json): chat model on vLLM :8000, embeddings and vision on Ollama :11437.
#   ./run.sh                  web view (http://127.0.0.1:5030)
#   ./run.sh ask "question"   any run.py command
#   ./run.sh pipeline --only corpus
#   ./run.sh load_graph       fill the FalkorDB graph
#   ./run.sh test             python -m pytest -q
#   ./run.sh setup            install requirements into .pylibs
# env: AEC_PYTHON (default python3), AEC_AGENT (another profile in config/agents, e.g. road-local)
set -euo pipefail
cd "$(dirname "$0")"
PY=${AEC_PYTHON:-python3}
AGENT=(); [ -n "${AEC_AGENT:-}" ] && AGENT=(--agent "$AEC_AGENT")

setup() { "$PY" -m pip install --target .pylibs -r requirements.txt; }

# Warn, without stopping, when a model server the profile uses does not answer.
check() {
  "$PY" - <<'PY' || true
import os, urllib.request
from aec_agent.config import load
c = load(agent=os.environ.get("AEC_AGENT") or None)
for name, url, path in (("llm", c.at("llm.base_url"), "/models" if c.at("llm.backend") == "openai" else "/api/tags"),
                        ("embeddings", c.at("retrieval.embed_url"), "/api/tags"),
                        ("vision", c.at("vision.base_url"), "/api/tags")):
    try:
        urllib.request.urlopen(url.rstrip("/") + path, timeout=3)
    except Exception:
        print(f"warning: {name} server {url} does not answer")
PY
}

[ "${1:-}" = setup ] && { setup; exit; }
[ -d .pylibs ] || "$PY" -c "import flask, falkordb, langgraph, pymupdf" 2>/dev/null || setup

case "${1:-web}" in
  web)        check; exec "$PY" run.py "${AGENT[@]}" web "${@:2}" ;;
  ask)        check; exec "$PY" run.py "${AGENT[@]}" "$@" ;;
  test)       exec "$PY" -m pytest -q "${@:2}" ;;
  load_graph) exec "$PY" deploy/load_graph.py ;;
  *)          exec "$PY" run.py "${AGENT[@]}" "$@" ;;
esac
