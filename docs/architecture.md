# 아키텍처

## 데이터 파이프라인

```
collect ─ prepare ─┬─ synthesize ───────────────┬─ benchmark ─ datasets ─ evaluate
                   └─ corpus ─┬─ graph ─────────┘   (정답지)    (용도별)    (전후 비교)
                              └─ index
```

각 단계는 `Stage` 하나다. 입력 단계, 관련 설정, 관련 파일의 지문이 그대로면 건너뛴다.
설정을 바꾸면 영향을 받는 단계만 다시 실행된다.

조각의 출처 필드 `source_id`(원본 `id`), `page_numbers`, `provenance`는 `gen_aec_syn_data`의 값을 그대로 옮긴 것이다.
DAPT에서 온 조각은 원본에 쪽 번호가 없어 `page_numbers`가 비어 있다. `page_range`는 문서 전체 쪽수인 경우가 있어 쪽 번호로 쓰지 않는다.
화면에 보일 출처 항목은 `config/web.json`의 `source_line`에서 정한다.
평가는 검색과 답변에 쓰이는 필드(`evaluation.py`의 `ANSWER_FIELDS`)가 바뀔 때만 답변을 다시 받는다.

| 단계 | 하는 일 | 산출물 |
|---|---|---|
| collect | 국토부 고시 첨부, 법제처 법령, KCSC API(키 필요) | `input_data/raw/` |
| prepare | HWP→HWPX 변환, 제목·코드 정리, 최신판 선별 | `input_data/docs/` |
| synthesize | `gen_aec_syn_data` 호출 (SFT, STaR, DPO, RLVR, DAPT, RAG) | `output/synthetic/` |
| corpus | 조문 단위 분할, 기존 v0.5.4 텍스트 결합 | `output/corpus/` |
| graph | 기준·조문·참조·수치·규칙표 → FalkorDB | `output/graph/` |
| index | BM25, bge-m3 벡터 | `output/index/` |
| benchmark | UC별 정답지. 한 번 만들면 고정 | `answer_keys/` |
| datasets | 파인튜닝, RAG, 벡터 DB, 그래프 DB용 내보내기 | `output/datasets/` |
| evaluate | 시스템별 채점과 대응 비교 | `output/evaluation/` |

## 데이터셋을 쓰는 곳

| 용도 | 위치 | 형식 | 쓰는 모듈 |
|---|---|---|---|
| 파인튜닝 | `datasets/finetune` | kcbench 학습 형식, 대화 형식 | `kcbench/training/sft.py` 등 외부 학습기 |
| 검색 RAG | `datasets/rag` | 조문 단위 JSONL | 외부 검색엔진. 에이전트는 같은 원본인 `corpus`를 읽음 |
| 벡터 DB | `datasets/vector` | npy + payload, 또는 JSONL | 외부 벡터 DB. 에이전트는 `index/vectors.npy`를 읽음 |
| 그래프 DB | `datasets/graph` | 노드·관계별 CSV | 외부 그래프 DB. 에이전트는 FalkorDB를 조회 |

## 에이전트

```
질문·사진 → look → understand → search → check → answer → verify → 답변
           사진 판독   규칙+모델    검색+참조  코드 판정  모델 서술  인용·숫자 확인
```

- **look:** 사진에 적힌 칸을 글로 옮겨 질문에 붙인다. 이후 글로 물은 것과 같은 경로로 판정한다. 읽은 내용은 화면에 보여 사용자가 확인한다.
- **understand:** 규칙이 먼저 읽고 모델은 빈 곳만 채운다. 질문에 없는 숫자는 버린다.
- **search:** 현행 조문을 찾고, 그래프에서 참조 조문을 따라간다. 보유하지 않은 기준은 따로 알린다.
- **check:** 도로 구조 규칙은 규칙표로 판정한다. 그 밖의 값은 모델이 찾은 기준을 원문과 대조한 뒤 코드가 비교한다.
- **verify:** 없는 인용과 근거 없는 숫자를 표시한다.

## 그래프 모형

```
(Norm)-[HAS_CLAUSE]->(Clause)-[REFERS_TO]->(Clause | Norm)
(Norm)-[SUPERSEDES]->(Norm)      (Clause)-[STATES]->(Limit)
(Clause)-[REQUIRES]->(Requirement)-[ABOUT]->(Property)
```

## 디자인패턴

| 패턴 | 쓰인 곳 | 이유 |
|---|---|---|
| Registry | `registry.py` | 이름으로 부품을 고른다. 추가할 때 기존 코드를 고치지 않는다 |
| Strategy | 검색기, 그래프, LLM, 채점기 | 설정으로 교체한다 |
| Template Method | `Stage`, `Collector`, `Exporter`, `ItemBuilder` | 공통 흐름은 한 번만 쓴다 |
| Adapter | `adapters/` | 기존 도구와 HWP 형식을 격리한다 |

## 정답지와 비교

- 문항은 규칙표, kcbench 채굴, 그래프 참조, 현장 말투 바꿔 쓰기, 사진 양식 다섯 방식으로 만든다.
- kcbench 채굴 문항은 모델이 한 번 걸러 적용 조건을 정답으로 잡은 문항을 뺀다. **사람 검수는 거치지 않았다.**
- 정답지는 만든 뒤 고정된다. 답변은 설정, 에이전트 코드, 코퍼스가 모두 같을 때만 재사용한다.
- `uc_design_*`의 정답은 에이전트와 같은 규칙표에서 나온다. 질문 해석과 연결이 맞는지를 재는 문항이지, 규칙표가 옳은지를 재지 않는다. 규칙표는 `test_checker.py`와 `test_ontology.py`가 확인한다.
- `uc_image_*`는 양식을 그려 촬영한 것처럼 만든 그림이다. 실제 현장 사진 성능은 재지 않는다.

## 웹 계층

| 구분 | 위치 | 역할 |
|---|---|---|
| Model | `queries/` | 산출물과 그래프 조회. HTTP를 사용하지 않는다. `output/`의 파일 형식은 여기와 `pipeline/`에서만 다룬다 |
| Controller | `web/routes/` | 화면별 주소 처리, 입력값 검사, 응답 형식 변환 |
| | `web/services.py` | 조회 객체 생성, 문서 링크 추가 |
| | `web/conversation.py` | 질의 1건의 번역, 에이전트 실행, 이벤트 전달 |
| View | `web/templates/`, `web/static/js/`, `web/i18n/` | 화면별 스크립트 1개, 공용 요소는 `parts.js` |

| 화면 | 주소 처리 | 조회 | 스크립트 |
|---|---|---|---|
| 검토 | `routes/chat.py` | `agent` | `chat.js` |
| 기준 검색 | `routes/search.py` | `agent/evidence.py` | `search.js` |
| 데이터 | `routes/data.py`, `routes/graph.py` | `queries/datasets.py`, `queries/graph.py` | `data.js`, `graph.js`, `map.js` |
| 성능 비교 | `routes/evaluation.py` | `queries/reviews.py` | `evaluation.js` |
| 측정 로그 | `routes/metrics.py` | `queries/catalog.py` | `metrics.js` |
| 문서 뷰어 | `routes/documents.py` | `queries/library.py` | `document.js` |

화면의 색, 탭, 건수, 그래프 모양은 `config/web.json`에 있다. 에이전트 프로필의 `settings`에서 `"web.limits.page_size"`처럼 바꿀 수 있다.
UML은 `docs/uml/*.puml`, 설명서는 `docs/presentation/`에 있다.

원문 링크는 수집기의 `locate`가 만든다. 법제처는 조문 주소가 있고, 국토부 고시 게시판은 없다.

한글 수식 글꼴의 전용 코드는 `glyphs.py`가 일반 글자로 바꾼다. PDF는 글자 위치로 분수와 첨자를 복원하고,
위치 정보가 없는 v0.5.4 텍스트는 글자만 바꾼다. 대응표는 `config/glyphs.json`이다.

## 측정 로그

`output/logs/`에 한 줄씩 쌓인다.

| 파일 | 내용 |
|---|---|
| `requests.jsonl` | 요청별 전체 시간, 첫 글자까지 시간, 단계별 시간, 모델 호출과 토큰, 판정, 없는 인용 수 |
| `pipeline.jsonl` | 단계별 소요 시간과 결과 건수 |
| `evaluation.jsonl` | 평가마다 시스템별 정답률, 설정, 정답지 지문 |

## 확장 방법

| 추가할 것 | 할 일 |
|---|---|
| 다른 분야의 에이전트 | `config/agents/`에 JSON 하나 (제목, 문구, 프롬프트, 어휘, 데이터 경로). `--agent 이름`으로 실행 |
| 자료 출처 | `config/sources.json`에 한 줄. 새 사이트면 `collectors/`에 클래스 하나 |
| 유스케이스 | `config/usecases/`에 JSON 하나. 새 출제 방식이면 `usecases/`에 클래스 하나 |
| 검토 항목·규칙표 | `config/ontology/road.json` |
| 검색기·그래프 DB·데이터셋 형식 | 해당 폴더에 클래스 하나, 설정에서 이름 지정 |
| 비교할 모델·설정 | `config.json`의 `evaluation.systems`에 한 줄 |

## 기술스택

| 역할 | 선택 | 이유 |
|---|---|---|
| 그래프 DB | FalkorDB | 규모(노드 약 2만)에 충분하고 설치가 가볍다. 외부 서비스로 제공할 때는 라이선스(SSPL/AGPL) 검토 필요 |
| 키워드 검색 | 글자 2개 단위 BM25 (scipy) | FalkorDB 전문검색은 한국어 형태를 다루지 않는다 |
| 벡터 | bge-m3 (Ollama) | 로컬 실행, 한국어 지원 |
| 사진 판독 | qwen3-vl 30B (Ollama) | 로컬 실행, 한국어 표 판독 |
| 에이전트 | LangGraph | 기존 Anchorage와 같은 구조 |
| 모델 | vLLM의 Qwen3.8 27B. OpenAI 호환 서버면 교체 가능 | 이미 운영 중 |
| 웹 | Flask + SSE, 외부 CDN 없음 | 폐쇄망에서도 동작 |

## 파이프라인 편집 화면

| 구성 | 위치 | 역할 |
|---|---|---|
| 흐름 정의 | `config/flows/*.json` | 단계, 연결, 바꾼 설정. `default.json`은 기본 파이프라인 |
| 설정 목록 | `config/flow_settings.json` | 단계별로 바꿀 수 있는 설정과 허용 범위 |
| `flows/__init__.py` | Model | 저장, 검증, 실행 순서, 설정 적용 |
| `flows/runner.py` | Model | 별도 프로세스 실행, 상태 기록, 중지 |
| `web/routes/flows.py` | Controller | `/api/flows`, `/api/flow-runs` |
| `web/static/js/flow.js` | View | LiteGraph(`static/vendor/litegraph`, MIT) 화면 |

- 기본 파이프라인 외의 흐름은 `output/flows/<이름>`과 별도 그래프에서 실행되어 검토 화면의 데이터를 바꾸지 않는다.
- 동시에 하나만 실행한다. 웹 서버를 재시작해도 실행은 계속된다.
- 새 `Stage`는 `Pipeline.ORDER`, `stage.<이름>`·`flow.about.<이름>` 문구를 추가하면 화면에 나타난다.
- 평가 단계는 `batch.server.auto`가 켜져 있으면 평가용 모델 서버를 직접 켜고 끈다.
