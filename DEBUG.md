# Running and debugging on another computer

Everything the agent reads is in this folder. Models are not included.

## Needs

- Python 3.12 and Docker. Linux, WSL2 or Windows.
- [Ollama](https://ollama.com) on port 11434. About 42 GB of GPU memory keeps all three models loaded.

## Setup, once

```bash
cd aec_ai_agent
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-debug.txt

ollama pull bge-m3                          # search
ollama pull qwen3.8:27b-mtp-q4_K_M          # answers
ollama pull qwen3-vl:30b                    # photos; text questions work without it

docker run -d --name aec-falkordb --restart unless-stopped -p 127.0.0.1:6390:6379 falkordb/falkordb
```

## Start

```bash
export AEC_AGENT=road-local
python deploy/load_graph.py                 # fills the graph; repeat after the container is made again
python run.py --agent road-local web        # http://127.0.0.1:5030
python run.py --agent road-local ask "설계속도 80km/h 주간선도로 평지, 종단경사 6% 적합해?"
python -m pytest -q                         # needs no models, no Docker
```

On Windows (one 8 GB GPU), `run.bat` uses the conda env `venv_lmm` if there is one, else makes `.venv`, and runs
everything with UTF-8 and `--agent road-win` (`qwen3:8b` on Ollama at 11434; `AEC_AGENT` and `AEC_PYTHON` change them):

```bat
run.bat                     :: web view
run.bat load_graph          :: python deploy\load_graph.py
run.bat ask "설계속도 80km/h 주간선도로 평지, 종단경사 6% 적합해?"
run.bat pipeline --only corpus
run.bat test
run.bat setup               :: install the requirements again
```

In VS Code open this folder, pick `.venv` as the interpreter, and use Run and Debug:
Web view, Ask one question, Pipeline: one stage, Tests.

## Settings for this computer

`config/agents/road-local.json` holds them. With a smaller GPU add another model, for example
`"llm.model": "qwen3:8b"`; accuracy was not measured with it. If Ollama is elsewhere, set
`llm.base_url`, `vision.base_url` and `retrieval.embed_url`.

## Pipeline

Run single stages: `python run.py --agent road-local pipeline --only corpus`.

- `synthesize` calls a model for every passage. It needs `ollama pull qwen3:30b-a3b` and
  `pip install -r tools/gen_aec_syn_data/requirements.txt`.
- `evaluate` shows as stale: the stored scores came from another model server. Running it asks
  every question again and replaces them.
- Keep the files in `answer_keys/`. A deleted one is made again with the current model, and the
  questions will differ from the ones behind the stored scores.
- `collect` downloads from the source sites; `KCSC_API_KEY` goes in `.env`.

| Folder | Holds |
|---|---|
| `aec_agent/` | code; starts at `run.py` |
| `config/` | all settings |
| `input_data/` | source documents |
| `output/` | corpus, graph, index, datasets, scores |
| `answer_keys/` | evaluation questions |
| `tools/` | data generator, kcbench miner, and the v0.5.4 documents the corpus uses |
