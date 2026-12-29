#!/usr/bin/env bash
# Collects what the demo needs into a clean folder and builds the image from it.
# Only what is listed here goes in: no .env, logs of questions, backups or raw downloads.
# usage: deploy/build.sh IMAGE[:TAG]      env: OLLAMA_DIR, GEN_TOOL
set -euo pipefail
cd "$(dirname "$0")/.."
IMAGE=${1:?usage: deploy/build.sh IMAGE[:TAG]}
OLLAMA_DIR=${OLLAMA_DIR:-$HOME/.local/ollama}; GEN_TOOL=${GEN_TOOL:-$HOME/project/gen_aec_syn_data}
CTX=$(mktemp -d); trap 'rm -rf "$CTX"' EXIT
APP="$CTX/app"; mkdir -p "$APP"/{output/{corpus,graph,index,datasets,evaluation,synthetic,logs},input_data/raw,tools/gen_aec_syn_data/src,config}
R="rsync -a --exclude __pycache__ --exclude *.bak-*"
$R aec_agent deploy answer_keys "$APP/"
$R config/ "$APP/config/"; find "$APP/config/flows" -name '*.json' ! -name default.json -delete
$R input_data/docs "$APP/input_data/"; cp input_data/raw/collected.json "$APP/input_data/raw/"
for d in corpus graph index datasets evaluation; do $R --exclude '*.md' "output/$d/" "$APP/output/$d/"; done
[ -d output/demo/evaluation ] && $R output/demo/evaluation/ "$APP/output/evaluation/"
cp output/state.json "$APP/output/"; cp output/synthetic/summary.json "$APP/output/synthetic/"
cp output/logs/pipeline.jsonl output/logs/evaluation.jsonl "$APP/output/logs/"
cp "$GEN_TOOL/config.json" "$GEN_TOOL/LICENSE" "$APP/tools/gen_aec_syn_data/"; cp "$GEN_TOOL/src/hwpx_extractor.py" "$APP/tools/gen_aec_syn_data/src/"
cp deploy/Dockerfile deploy/requirements.txt "$CTX/"
$R --exclude cuda_v12 --exclude vulkan "$OLLAMA_DIR/" "$CTX/ollama/"
if grep -rlE "hf_[A-Za-z0-9]{30}|sk-[A-Za-z0-9_-]{24}|BEGIN (RSA|OPENSSH)|$HOME" "$APP" --include='*.json' --include='*.py' --include='*.sh' --include='*.jsonl' --include='*.env'; then
  echo "refused: the files above hold a key or a path of this machine" >&2; exit 1
fi
du -sh "$APP" "$CTX/ollama"
docker build -t "$IMAGE" "$CTX"
