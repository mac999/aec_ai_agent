#!/usr/bin/env bash
# A separate vLLM server for bulk work, so the shared one on :8000 is left alone.
# vLLM 0.27.1 with this model has died of a GPU MMU fault (Xid 31) under sustained
# concurrent load, with and without speculative decoding. Prefill runs in one chunk to
# avoid the known trigger, but a crash is still possible: start it again and rerun the
# stage, which keeps the answers it already has.
# usage: serve_batch.sh start|stop    env: MODEL, NAME, PORT, GPU, VLLM_BIN
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL=${MODEL:-$HOME/models/Qwen3.8-27B-NVFP4}; NAME=${NAME:-qwen3.8-27b-nvfp4}
PORT=${PORT:-8010}; GPU=${GPU:-2}; VLLM=${VLLM_BIN:-$HOME/miniconda3/envs/dl/bin/vllm}
PIDFILE=output/serve_batch.pid
case "${1:-start}" in
  start)
    if ss -ltn | grep -q ":$PORT "; then echo "port $PORT already in use"; exit 0; fi
    mkdir -p output
    CUDA_VISIBLE_DEVICES=$GPU setsid nohup "$VLLM" serve "$MODEL" --served-model-name "$NAME" \
      --host 127.0.0.1 --port "$PORT" --max-model-len 24576 --max-num-seqs 8 --max-num-batched-tokens 24576 \
      --gpu-memory-utilization 0.45 --kv-cache-memory-bytes $((12 * 1024 ** 3)) --enable-prefix-caching \
      --reasoning-parser qwen3 > output/serve_batch.log 2>&1 < /dev/null &
    echo $! > "$PIDFILE"
    until curl -sf -m 3 "http://127.0.0.1:$PORT/v1/models" > /dev/null; do
      kill -0 "$(cat "$PIDFILE")" 2>/dev/null || { tail -20 output/serve_batch.log; exit 1; }
      sleep 3
    done
    echo "ready on 127.0.0.1:$PORT (gpu $GPU)" ;;
  stop)
    [ -f "$PIDFILE" ] && kill "$(cat "$PIDFILE")" && rm "$PIDFILE" && echo stopped ;;
esac
