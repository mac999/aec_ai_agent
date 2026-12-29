# AEC AI Agent

Reviews road design and construction values against Korean standards (road
structure rule, KDS, KCS). Give it a value; it finds the clause that applies,
judges compliance, cites the source, and asks for any condition it is missing.

Numbers are compared in code. The language model reads the question, points at
the passage that holds a limit, and writes the explanation. A limit it names is
used only if the quoted text is found verbatim in that passage.

![Review of a design value](docs/presentation/images/01_review.png)

| | |
|---|---|
| ![Photo of a sheet](docs/presentation/images/02_photo.png) | ![Source clause](docs/presentation/images/04_document.png) |
| A photographed sheet, judged value by value | The cited clause, opened at its place |
| ![Graph](docs/presentation/images/09_graph.png) | ![Answer keys](docs/presentation/images/10_eval.png) |
| Clauses, norms and limits as a graph | Answer keys and every system's answers |
| ![Datasets](docs/presentation/images/06_dataset.png) | ![English, dark](docs/presentation/images/12_dark_en.png) |
| Datasets for fine-tuning, RAG, vectors and graph | English and dark mode |

## Quick start

```bash
pip install --target .pylibs -r requirements.txt      # or use a virtual environment
docker run -d --name aec-falkordb --restart unless-stopped \
  -p 127.0.0.1:6390:6379 -v "$PWD/output/falkordb:/var/lib/falkordb/data" falkordb/falkordb

python run.py pipeline      # collect, build datasets, graph, index, answer keys, scores
python run.py web           # http://127.0.0.1:5030
./run.sh                    # the same, after checking the model servers; ./run.sh ask "..." and so on
python run.py ask "설계속도 80km/h 주간선도로 평지, 종단경사 6% 적합해?"
python run.py ask "이 표가 기준에 맞아?" --image sheet.jpg    # photo, scan or PDF
python run.py metrics                                    # latency and token summary
python run.py status
python -m pytest -q
```

Needs Ollama with `bge-m3` and `qwen3-vl:30b`, and a chat model on any OpenAI-compatible server or
Ollama. Both are set in `config/config.json`.

A stage reruns only when its settings, files or upstream stages changed. Run
part of the pipeline with `--only corpus,graph`, or redo it with `--force`.

## Settings

| File | Holds |
|---|---|
| `config/agents/*.json` | one agent each: title and wording, sample questions, prompts, vocabulary, and which data it uses |
| `config/config.json` | which agent to run, paths, models, retrieval, graph, dataset exports, systems to compare |
| `config/web.json` | tabs, colours, font, panel sizes, limits, graph shapes, dataset fields |
| `config/sources.json` | where documents are collected from |
| `config/ontology/road.json` | vocabulary and rule tables |
| `config/usecases/*.json` | one use case each: item builder, grader, parameters |
| `.env` | keys: `KCSC_API_KEY` (KCSC open API), `LLM_API_KEY` (hosted model) |

## Datasets

`output/datasets/` has one folder per purpose:

| Folder | For | Format |
|---|---|---|
| `finetune` | fine-tuning | `train_*/valid_*` JSONL as `kcbench/training` reads them, and `train_chat.jsonl` |
| `rag` | text search | clause-level passages with citation fields |
| `vector` | vector database | `vectors.npy` with `payload.jsonl`, or upsert JSONL |
| `graph` | graph database | bulk-load CSV per node label and relation |

Documents behind the answer keys are kept out of `finetune`.

## Pipeline flows

The Pipeline page edits, runs and watches flows. A flow is a JSON file in
`config/flows`: which stages run, how they are joined, and the settings that
differ from `config/config.json`. `default.json` is the pipeline as configured.

```bash
python run.py --flow NAME pipeline      # the same from a terminal
python run.py --flow NAME web --port 5031     # the agent on that flow's results
```

Any flow but the default works in `output/flows/NAME` and in a graph of its own,
starting from a copy of the current results. Which settings a flow may change,
and their limits, is listed in `config/flow_settings.json`. Runs and logs are in
`output/flow_runs`. `web.flow.edit` and `web.flow.run` in `config/web.json` turn
saving and running off.

## Demo server

`config/agents/road-demo.json` runs every model on one Ollama server (one 48 GB
GPU), is open to anyone with the address and allows no pipeline runs.

```bash
deploy/build.sh IMAGE:TAG               # image without models; they download to /workspace once
bash /workspace/aec/run.sh              # in a pod set up without an image: start again after a stop
```

Set `AEC_PASSWORD` (12 characters or more) before starting to require a password.

## Before/after comparison

`answer_keys/` holds the frozen questions. `evaluation.systems` in
`config/config.json` lists what to compare as setting overrides:

```json
"finetuned": {"set": {"llm.backend": "ollama", "llm.base_url": "http://127.0.0.1:11437", "llm.model": "my-model"}}
```

`python run.py pipeline --only evaluate` asks each system the same questions and
writes `output/evaluation/report.md` with a paired significance test. To rebuild
a key on purpose, delete its file in `answer_keys/`.

Accuracy on the 678 frozen questions (agent vs. `rag_bm25`: p < 0.05). A missing
orange dot is hidden under the blue one, at the same value.

![Accuracy by system and use case](docs/images/evaluation.png)

Bulk work goes to a separate model server so a shared one is left alone:

```bash
scripts/serve_batch.sh start     # settings under "batch" in config/config.json
python run.py pipeline --only evaluate
scripts/serve_batch.sh stop
```

## Another agent

The program holds no subject of its own. To make an agent for another field,
copy `config/agents/road.json` and change:

- `text`: title, first screen, sample questions (Korean and English)
- `settings`: `sources`, `ontology`, `usecases`, and separate `paths.*` and `graph.name`
- `prompts`, `vocabulary`, `translations`: wording and synonyms of the field

```bash
python run.py --agent fire pipeline
python run.py --agent fire web --port 5031
```

## Web view

- **Data:** select a dataset to read its records, search vectors by meaning, or walk the graph.
  "View as a graph" draws the ontology, or 1 to 3 hops around a node; double-click opens more neighbours.
- **Comparison:** select a use case to see each question, its key, the source clause and every answer.
- **Sources:** each opens at the cited clause. Statutes also open at the article on law.go.kr.
  Notices on molit.go.kr have no address per clause, so those open in the built-in viewer.


Korean and English, light and dark, and three resizable panels: source panel
width, reference panel height, question box height. Drag a divider, use the
arrow keys on it, or double-click to reset. Choices are kept in the browser;
first-visit defaults are in `config/web.json`.

In English the question is put into Korean before it is judged and the answer
is written in English. Clause text and titles stay in Korean. The answer keys
measure Korean only. To add a language, add one file to `aec_agent/web/i18n/`.

## Performance logs

`output/logs/` keeps one JSON line per request, stage run and evaluation. The
web view shows them under 측정 로그. Question text is left out unless
`logging.store_questions` is true.

## Sibling projects

`gen_aec_syn_data` and `kcbench` are run as subprocesses with a config written
here. Nothing is written to them.

See `docs/requirements.md` and `docs/architecture.md`.

## License

MIT. See `LICENSE`.
