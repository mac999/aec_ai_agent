# 요구사항

## 목적
도로 설계·시공 값을 입력하면 적용 조문을 찾아 적합 여부를 판정하고, 근거 조문과 부족한 정보를 함께 보여 준다.

## 기능 요구사항

| 번호 | 요구사항 | 구현 | 확인 |
|---|---|---|---|
| R1 | 부족한 KDS/KCS 원문 수집, `input_data`에 저장 | `collectors/`, `config/sources.json` | `test_pipeline.py` |
| R2 | 기존 도구로 학습용·RAG용·그래프용 합성 데이터 생성 | `adapters/tools.py`, `pipeline/synthesize.py` | 단계별 산출물 |
| R3 | 파인튜닝, 검색 RAG, 벡터 DB, 그래프 DB용 데이터셋 분리 | `exporters/` | `output/datasets/manifest.json` |
| R4 | UC별 정답지, 새 UC는 설정 추가로 확장 | `usecases/`, `config/usecases/*.json` | `answer_keys/manifest.json` |
| R5 | 전후 성능 비교 (같은 문항, 유의성 검정) | `evaluation.py` | `test_evaluation.py` |
| R6 | 적합 판정, 부족한 조건 되묻기, 근거 인용 | `agent/`, `checker.py` | `test_agent.py`, `test_checker.py` |
| R7 | 웹뷰 | `web/` | `test_graph_web.py` |
| R7-2 | 제목·문구 설정화, 데이터셋·그래프·정답지 열람, 조문 위치 링크 | `config/agents/`, `queries/`, `web/routes/` | `test_profile.py`, `test_browse.py` |
| R7-1 | 웹뷰 한영 전환, 다크 모드, 패널 크기 조절 | `web/language.py`, `web/i18n/`, `web/static/ui.js` | `test_language.py`, 브라우저 확인 |
| R9 | 사진·스캔·PDF 질의, 이미지 문항도 정답지에 포함 | `vision.py`, `usecases/image_sheet.py` | `test_multimodal.py` |
| R10 | 성능 측정 로그 (요청, 파이프라인, 평가 이력) | `telemetry.py`, 웹 "측정 로그", `run.py metrics` | `test_multimodal.py` |
| R8 | 가변 설정은 JSON 파일에 | `config/*.json` | `test_every_configured_part_exists`, `test_web_settings.py` |

## 제약
- `gen_aec_syn_data`, `kcbench`, `anchorage`, `train_data_*`는 읽기만 한다. 두 도구는 외부 설정 파일로 실행하며 결과는 이 프로젝트에만 쓴다.
- 수치 비교는 코드가 한다. 모델이 제시한 기준은 조문 원문에 그대로 있을 때만 쓴다.
- 현행판만 검색한다. 대체된 판은 그래프에 이력으로 남긴다.
- 평가 같은 대량 작업은 공용 모델 서버를 쓰지 않는다. `config.json`의 `batch`에 적은 전용 서버를 쓴다.
- 첨부한 사진은 저장하지 않는다. 질문 원문은 기본값에서 로그에 남기지 않는다.
- 정답지에 쓰인 문서는 파인튜닝 데이터에서 뺀다.

## 범위 밖
- 설계도서·BIM 파일 자동 판독, 구조 계산, 법적 효력이 있는 판정.
