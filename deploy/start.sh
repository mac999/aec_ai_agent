#!/usr/bin/env bash
# Starts everything in the container. Only the web view listens beyond localhost.
set -uo pipefail
cd "$(dirname "$0")/.."
VOLUME=${VOLUME:-/workspace}; PORT=${PORT:-5030}; GRAPH_MODULE=${GRAPH_MODULE:-/opt/falkordb/falkordb.so}
MODELS=${MODELS:-"qwen3.8:27b-mtp-q4_K_M qwen3-vl:30b bge-m3:latest"}
export OLLAMA_MODELS="$VOLUME/ollama" OLLAMA_HOST=127.0.0.1:11434 OLLAMA_KEEP_ALIVE=-1 \
       OLLAMA_MAX_LOADED_MODELS=3 OLLAMA_NUM_PARALLEL=${OLLAMA_NUM_PARALLEL:-2} OLLAMA_FLASH_ATTENTION=1
# A rented container may use a few cores but sees all of the host's. One thread per visible core
# overruns the CPU quota, and the pauses halve the answer speed, although the models are on the GPU.
export LLAMA_ARG_THREADS=${THREADS:-4}
export LLAMA_ARG_THREADS_BATCH=$LLAMA_ARG_THREADS OMP_NUM_THREADS=$LLAMA_ARG_THREADS OPENBLAS_NUM_THREADS=$LLAMA_ARG_THREADS
mkdir -p "$OLLAMA_MODELS" /var/lib/graph

# The web view is open to anyone with the address, unless AEC_PASSWORD is set.

redis-server --bind 127.0.0.1 --port 6390 --save "" --dir /var/lib/graph --loadmodule "$GRAPH_MODULE" > /var/log/graph.log 2>&1 &
(while :; do ollama serve >> /var/log/ollama.log 2>&1; echo "model server ended; starting it again"; sleep 3; done) &
python3 deploy/load_graph.py || exit 1

(
  until curl -sf -o /dev/null http://127.0.0.1:11434/api/version; do sleep 1; done
  for m in $MODELS; do
    until ollama show "$m" > /dev/null 2>&1; do echo "downloading $m"; ollama pull "$m" > /var/log/pull.log 2>&1 || sleep 10; done
  done
  echo "models are on the volume; loading them"
  until python3 deploy/warm_up.py 2> /var/log/warm_up.log; do echo "loading failed; trying again"; sleep 5; done
  echo "ready"
) &

exec gunicorn aec_agent.web.wsgi:app --bind "0.0.0.0:$PORT" --worker-class gthread --workers 1 --threads 24 --timeout 0 --access-logfile /dev/null
