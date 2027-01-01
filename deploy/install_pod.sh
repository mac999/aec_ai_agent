#!/usr/bin/env bash
# Runs the demo in a plain Ubuntu 24.04 pod, without an image registry. Everything lives on the volume:
#   /workspace/aec/{app,bin,ollama,venv}   /workspace/ollama (models)
# The first run installs; later runs start, and install again only what requirements.txt added.
# Start on every pod start: set the pod's Container Start Command to
#   bash -c "bash /workspace/aec/run.sh; exec /start.sh"
set -euo pipefail
ROOT=${ROOT:-/workspace/aec}; OLLAMA_VERSION=${OLLAMA_VERSION:-0.33.3}
if [ ! -x "$ROOT/ollama/bin/ollama" ]; then
  mkdir -p "$ROOT/ollama"
  curl -fL --retry 3 -sS "https://github.com/ollama/ollama/releases/download/v$OLLAMA_VERSION/ollama-linux-amd64.tar.zst" |
    tar --zstd -x -C "$ROOT/ollama" --no-same-owner --exclude='*cuda_v12*' --exclude='*vulkan*' --exclude='*mlx*'
fi
REQ="$ROOT/app/deploy/requirements.txt"
if [ ! -x "$ROOT/venv/bin/gunicorn" ] || ! cmp -s "$REQ" "$ROOT/venv/requirements.installed"; then
  [ -x "$ROOT/venv/bin/python" ] || python3 -m venv "$ROOT/venv"
  "$ROOT/venv/bin/pip" install -q --no-cache-dir -r "$REQ" && cp "$REQ" "$ROOT/venv/requirements.installed"
fi
export PATH="$ROOT/ollama/bin:$ROOT/venv/bin:$ROOT/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 AEC_AGENT=road-demo GRAPH_MODULE="$ROOT/bin/falkordb.so"
if curl -sf -o /dev/null http://127.0.0.1:5030/healthz; then echo "already running"; exit 0; fi
setsid nohup bash "$ROOT/app/deploy/start.sh" > /var/log/aec.log 2>&1 < /dev/null &
echo "started; log: /var/log/aec.log"
