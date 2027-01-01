# AEC AI Agent

Reviews road design and construction values against Korean standards (road
structure rule, KDS, KCS). Give it a value; it finds the clause that applies,
judges compliance, cites the source, and asks for any condition it is missing.

Numbers are compared in code. The language model reads the question, points at
the passage that holds a limit, and writes the explanation. A limit it names is
used only if the quoted text is found verbatim in that passage.

![30-second tour of the web view](docs/images/tour.gif)

30-second tour: design review, formula check, photo, batch review, search, datasets, graph and answer keys
([MP4](docs/images/tour.mp4)).

![Review of a design value](docs/images/screen_review.png)

| | |
|---|---|
| ![Photo of a sheet](docs/images/screen_photo.png) | ![Source clause](docs/images/screen_clause.png) |
| A photographed sheet, judged value by value | The cited clause, opened at its place |
| ![Graph](docs/images/screen_graph.png) | ![Answer keys](docs/images/screen_comparison.png) |
| Clauses, norms and limits as a graph | Answer keys and every system's answers |
| ![Datasets](docs/images/screen_dataset.png) | ![English](docs/images/screen_english.png) |
| Datasets for fine-tuning, RAG, vectors and graph | The same review in English |
| ![Formula check](docs/images/screen_calc.png) | ![Batch review](docs/images/screen_batch.png) |
| A formula worked out and checked against its range, with Word/PDF report buttons | Batch review of an Excel or CSV file |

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

## Data

| Step | Amount |
|---|---|
| Sources | 12 public sources of the Ministry of Land, Infrastructure and Transport and the national law service: 47 files, 53 MB |
| Collected standards | 102 documents: geotechnical 61, tunnel 25, road 12, bridge 4 |
| Added from the v0.5.4 corpus | 138 documents, 5 of them superseded |
| Corpus | 240 documents, 13,156 passages, 7.6 million characters |
| Used in search | 235 current documents, 11,735 passages, each with a 1,024-dimension vector |
| Graph | 19,634 nodes (12,042 clauses, 6,193 limits, 1,019 standards) and 23,918 relations |
| Fine-tuning rows | 5,897 in five datasets; 49 documents held out |
| Answer keys | 678 questions in 9 use cases, 80 of them with a photo |

![Passages by field and fine-tuning rows](docs/images/data.png)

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

To start the demo each time the pod starts, set the pod's Container Start Command (RunPod console, Edit Pod):

```bash
bash -c "bash /workspace/aec/run.sh; exec /start.sh"
```

The models take about two minutes to load after a start. Until they answer, the page says so and holds questions.
`run.sh` installs again only what `deploy/requirements.txt` added since the last start.

Set `AEC_PASSWORD` (12 characters or more) before starting to require a password. `THREADS` (default 4) sets the CPU threads per model server; keep it below the cores the container may use.

## Performance

Accuracy on the 678 frozen questions. The agent is right on 91.4 %, plain BM25 search on 85.1 %
(p < 0.05) and the model without any source on 27.4 %.

![Accuracy by system and use case](docs/images/evaluation.png)

An orange ring around a blue dot means the same value. Most of the gain is in the
design checks, on text and on photos. The agent is not better than plain search on `spec_limit`
and `spec_verdict`, and `cross_reference` is still weak: 4 of 15.

With the smaller Q4 model of the demo server the agent reached 92.3 %, no significant difference.

### Revision 0.6

Same 678 questions, same Q4 model, run on the demo server (A40, four at a time, 2027-01-01).
The agent rose from 92.3 % to 94.8 %: 18 questions gained, 1 lost (McNemar p < 0.001).

![Accuracy before and after revision 0.6](docs/images/revision_accuracy.png)

- `cross_reference` 6 → 13 of 15: a clause that defers to another one now brings that clause's limit.
- `spec_verdict` +6.5 %: the measured value is read from the question when the model misses it,
  and limits in flattened tables or stated as a prohibition (`5mm 이상 발생하여서는 안`) are confirmed.
- The one loss (`uc_spec_verdict-be766fb6200b`) is an answer-key error: the source requires no
  pressure drop for 5 minutes or more, so 6 minutes passes; the key expects a fail.

![Check by topic before and after](docs/images/revision_topics.png)

![Median response time before and after](docs/images/revision_latency.png)

Times are not comparable one to one: 0.5 ran on an RTX PRO 6000 six at a time, 0.6 on the A40 of
the demo server four at a time. `python docs/revision_charts.py` draws these three charts.

![Median response time](docs/images/latency.png)

Times are from the evaluation run, six questions at a time. Reading the photo takes most of a photo question.
`python docs/charts.py` draws these charts and the data chart again (needs `matplotlib`).

## Check by topic

24 questions in everyday wording, asked one by one with `./run.sh ask` on Ubuntu with the default
profile (2026-12-30). The expected values were taken from the source text before the run. All 24
answers gave the right limit, or rightly said that a condition or a standard was missing.
Each took 2 to 4 s including start-up. Full output: [docs/topic_check.md](docs/topic_check.md).

| Topic | Question | Answer | Verdict line |
|---|---|---|---|
| Curve radius | 설계속도 100km/h, 최대 편경사 6%인데 평면곡선 반지름을 430m로 잡았어. 괜찮아? | Fail: at least 460 m | Fail |
| Stopping sight distance | 설계속도 70km/h 도로에서 정지시거 110m 확보했습니다. 기준 만족하나요? | Pass: at least 100 m | Pass |
| Grade | 산지에 있는 집산도로, 설계속도 50km/h, 종단경사 10.5%면? | Conditional: 10 % or less, 11 % where justified | Conditional |
| Lane width | 지방지역 설계속도 80km/h 도로 차로폭 최소 얼마야? | 3.5 m | Limit |
| Right shoulder | 도시지역 설계속도 80km/h, 오른쪽 길어깨 1.2m로 하려는데 돼? | Fail: at least 1.5 m; 0.5 m beside climbing lanes, in tunnels and on bridges | Conditional |
| Vertical clearance | 간선도로 위로 육교를 놓는데 시설한계 높이 4.3m면 되나요? | Fail: at least 4.5 m; lists the exceptions | Conditional |
| Cross slope | 아스팔트 포장 차로 횡단경사를 2.5%로 했는데 맞아? | Fail: 1.5 to 2 % | Fail |
| Missing condition | 종단경사 5%로 설계했는데 적합한가요? | Asks for road class, terrain and design speed | Undecided |
| Several values | 지방지역 고속국도 평지, 설계속도 100km/h, 차로폭 3.6m, 오른쪽 길어깨 2.5m, 종단경사 3% | Lane 3.6 m pass, grade 3 % pass, shoulder 2.5 m fail (3 m) | Pass, Pass, Conditional |
| Block pavement | 차도용 블록포장에서 블록 표층 두께 80mm로 시공해도 되나? | Fail: at least 100 mm | Fail |
| Culvert drainage | 횡단배수관 최소관경 기준 알려줘 | 1,000 mm; 800 mm where unavoidable | - |
| Noise barrier | 방음벽 비상 출입문은 몇 미터마다 설치해야 하지? | One every 250 m, for barriers of 500 m or longer | - |
| Shotcrete | 고강도 숏크리트 28일 강도가 32MPa 나왔는데 합격이야? | Fail: at least 35 MPa | Fail |
| Tunnel lighting | 터널 막장 작업장소 조도가 60럭스인데 문제 없나? | Fail: at least 75 lux | Fail |
| GFRP bar (bridge) | G22 GFRP 보강근 인장강도 820MPa면 교량에 쓸 수 있나요? | Pass: at least 800 MPa for G19 and up | Pass |
| Culvert backfill | 암거 뒤채움할 때 양쪽 높이 차이를 1.3m까지 벌려도 돼? | Fail: 1.0 m or less | Fail, but quotes 200 mm (1) |
| Soil nail plate | 네일 정착판 크기 300x300mm, 두께 10mm 써도 될까? | Fail: at least 12 mm thick at this size | Pass, Fail |
| Rockfall fence | 낙석방지울타리 와이어로프 외접원지름 최소값은? | 18 mm | - |
| Slope greening | 비탈면 녹화에 쓸 유기질 비료 유기물 함량이 22%야. 사용 가능해? | Fail: at least 25 % | Fail |
| Reinforced soil wall | 보강토옹벽 보강재 장기인장강도 발생 시 변형률 4%면 기준에 맞아? | Pass: 5 % or less | Pass |
| Instrumentation | 간극수압계 팁 필터 간극크기가 100μm인 제품을 써도 되나? | Fail: 80 μm or less | Fail |
| English | Rural road, design speed 100 km/h, right shoulder width 2.5 m. Does it comply? | Fail: at least 3 m (answered in Korean, 3) | Conditional |
| Not in the standards | 아파트 층간소음 기준은 몇 dB이야? | Says the standards do not cover it | - |
| Unrelated | 오늘 점심 메뉴 추천해줘 | Says the standards do not cover it | - |

Verdict lines as of revision 0.6 (rerun 2027-01-01). Known gaps:

1. Culvert backfill: the verdict line takes the 200 mm layer limit for corrugated steel culverts
   instead of the general 1.0 m; the verdict itself is right.
2. Soil nail plate: the plate size 300 mm gets its own, needless line.
3. `ask` has no language option and answers in Korean; the web view has one.
4. A clause that defers to another article (`제3조` → `제6조`) does not always give the period.
5. Asphalt compaction standards (KCS 44 50 05) are not in the corpus yet.

Photos: `vision.max_tokens` is now 6000, and a reading with no fields is asked again without thinking.

## Before/after comparison

`answer_keys/` holds the frozen questions. `evaluation.systems` in
`config/config.json` lists what to compare as setting overrides:

```json
"finetuned": {"set": {"llm.backend": "ollama", "llm.base_url": "http://127.0.0.1:11437", "llm.model": "my-model"}}
```

`python run.py pipeline --only evaluate` asks each system the same questions and
writes `output/evaluation/report.md` with a paired significance test. To rebuild
a key on purpose, delete its file in `answer_keys/`.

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

- **Review:** each answer can be saved as a Word or PDF report (question, verdicts, answer, cited clauses).
  "Batch review" takes an Excel or CSV file with item, value, unit and conditions columns (or one question column),
  judges up to 50 rows and returns the results as Excel (example: `docs/batch_sample.csv`). Chats are kept in the browser, last 20, and can be opened again.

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

## Revision history

| Version | Date | Changes |
|---|---|---|
| 0.6 | 2027-01-01 | Formula check (clothoid A), cross-references, lux/μm and day/minute units, readiness banner, Word/PDF report, batch review from Excel/CSV, saved chats; 94.8 % on the demo server |
| 0.5 | 2026-12-30 | Follow-up messages keep the context of earlier turns; `설계속도 100km` is read as km/h; demo server writes answers about twice as fast (CPU threads limited to the quota) |
| 0.4 | 2026-12-30 | `run.sh` for Ubuntu, `road-win` profile for one 8 GB GPU, check by topic, data and performance charts, dark images, MIT license |
| 0.3 | 2026-12-29 | First version on GitHub. Runs on Windows with `run.bat`; `road-local` profile for one computer |
| 0.2 | 2026-12-29 | Pipeline page to edit and run flows, source fields in the corpus and datasets, demo server |
| 0.1 | 2026-12-28 | Agent with search, graph and rule tables; photo input; data pipeline; answer keys and evaluation; web view |

## License

MIT. See `LICENSE`.
