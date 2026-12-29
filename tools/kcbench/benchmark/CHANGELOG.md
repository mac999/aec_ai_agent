# Changelog

측정으로 뒷받침된 변경만 기록합니다. 근거가 된 수치를 함께 남기는 이유는, 그
수치를 다시 얻는 데 시간이 오래 걸리기 때문입니다.

## Unreleased

- `llm.py`: `anthropic:<model>` and `openai:<model>` work wherever a model is
  named (eval, matrix, rag, ece, selfcheck, judges; OpenAI also for embeddings).
  Names without a prefix still go to Ollama.
- `screen_items.py` (`cb.py screen`): the `auto_review` model judges every mined
  item and `--apply` drops the rejected ones; off in `build` by default.
  Replaying the 260-item v0.5.4 review through the drop rule, the share the
  expert called broken or ambiguous falls from 21.9% (57/260) to 4.0% (7/174);
  36 items the expert called ok go with them. The expert saw the model's
  verdicts, so the agreement is an upper bound. By track: uc1 44% to 7%, uc6 v2
  35% to 0%, uc7 v2 16% to 14%.

## v4.6 — 2026-12-02: citation track, full-corpus retrieval baseline

- `build_citation.py` (`cb.py citation`, builder `citation_from_items`): uc8
  reuses keyed numeric and nameset items from track2, uc1, uc2 and the probe,
  keeps their split, and keys the clause as the nearest heading (제N조, 제N조의M
  or 2.5.1) above the answer in the source chunk. Kept only when the passage
  carries two or more headings, the question does not name the clause, and no
  [별표] / 부칙 / 별지 lies between the heading and the answer. The source item's
  `clause` is dropped: the closed-book and RAG hint would name it, which gave
  the key away in 30 items, and it disagreed with the heading above the answer
  in 34 more. The format example is a placeholder (N.N.N); with a real number
  there, one arm copied it in 174 of 286 replies. 255 items, 65 held out.
- `evaluate.py`: grader type `cited` scores the answer with the source item's
  own grader and the clause apart (`citation`, `citation_section`, `both`).
  Closed-book citation is 0.004-0.012 on every arm once the hint is gone (it
  was ~0.11 with it). Open book, Qwen3-8B: base 0.776, v052 0.694 (p=0.007),
  v053-full 0.698 (p=0.012), v053-n2202 0.788 (n.s.); answer correctness rises
  on all three, so training on v052 or the full v053 set teaches the answer
  and loses the clause.
- `rag_baseline.py`: retrieves from the whole generated corpus (rag_corpus +
  dapt chunks, 26,706, deduped by sha256; hit = the item's chunk digest), names
  the document as closed book does, embeds with bge-m3, and keeps the uc5
  scenario in the question. nomic-embed-text ranked the gold chunk around 50th
  on Korean (recall@3 0 on the smoke set). Qwen3-8B base, closed / RAG / open:
  track2 0.119 / 0.498 / 0.896, uc1 0.111 / 0.457 / 0.835, uc2 0.128 / 0.291 /
  0.966, uc5 0.002 / 0.196 / 0.431, uc8 citation 0.008 / 0.196 / 0.776.
  Recall@3 0.22-0.62. Retrieval closes about half of the closed-open gap,
  a fifth on uc2.

## v4.5 — 2026-11-24: training prompt layout, cluster intervals, split marks

- `training/sft.py`: `--prompt-format eval-ko|eval-en` trains with the
  benchmark's own qa.open / qa.closed layout instead of the legacy
  `{instruction}\n\n[조문]\n{context}`; `--no-json-fallback` stops an input
  with no context string from training as the JSON of its metadata (189 of
  the 2,202 n2202 rows, 8.6%, did); `--target json` learns the
  {answer, evidence, final_label} object. Checkpoints now save `optimizer.pt`
  and a resume puts the cosine schedule back at its step instead of
  restarting it; `resume_sft.sh` passes the data file through. Defaults are
  the legacy behaviour, so the v053cmp arms are unchanged.
- `compare.py`: every paired test also reports a document-cluster bootstrap
  interval (documents drawn with replacement, items travel with them) and
  'significant' now requires that interval to exclude zero too. On the v053
  v052-arm comparison the uc5 gain holds by document ([+0.147, +0.286], 38
  documents) and uc6 v2 holds ([+0.101, +0.204], 106); the held-out-only uc5
  gain does not (7 documents, [-0.005, +0.408]). Per-item records carry `doc`
  from this version on.
- Keys: `track2_sft.mark_split` stamps `split: holdout` on the fixed tracks;
  `drop_conflicting_questions` removes a question keyed with two answers in
  one track (3 groups in v0.5.4). v0.5.4 rebuilt: track2 211, uc1 129, uc2 148,
  uc4 151, uc6 410/400, uc7 146/130.

## v4.4 — 2026-11-24: training split with nested digests, near-duplicate exclusion and a validation set

`make_train_split.py` reads a `split` section (absent in config_kr.json, so the
v0.5.3 files rebuild byte for byte - checked): `nested_fields` hashes every
string a row carries (input.context, output.answer, chosen/rejected), not only
the five top-level fields; `near_duplicate_ngram` / `_threshold` drop a row
whose text shares that share of character n-grams with any held-out chunk,
which is what an amendment notice next to the clause it amends looks like;
`valid_fraction` splits documents into train/valid by a hash of the folder and
writes `valid_<kind>.jsonl` with a `split` field on every row.

On the v0.5.3 generated data with nested fields, 12-grams at 0.5 and a 10%
validation share: near-duplicates drop sft 902 / star 813 / dpo 864 / rlvr 1,019
/ dapt 317 rows from 128 documents (about 7% of the training rows); the exact
digest had caught 36 dapt rows. The validation side takes 68 documents (sft 725
rows). To be used for the key after the regenerated data (v0.5.5).

## v4.3 — 2026-11-24: v0.5.4 key, mining rules repaired after the expert review

The 48 defective or ambiguous keys of the 235-item review fall into seven
shapes, and each became an admission rule in `build_tracks.py`, switched on in
`config_kr_v054.json` and off by default, so `config_kr_v053.json` still
rebuilds the v0.5.3 files byte for byte (checked after every change).

| defect in the review | rule (track2_sft.*) |
|---|---|
| figure in a grading band or table cell read as a limit (19 items) | `reject_grading_bands`: band vocabulary, three like figures within 150 chars with no verb, six or more cells around the figure |
| figure opens a condition ("70% 미만이면 수정 요구") | `reject_conditions`: a conditional ending right after the qualifier |
| permissive or recommending sentence ("할 수 있다", "권장") | `require_requirement_sentence`: a deontic ending after the figure, or in the list's lead-in |
| negated qualifier ("40%를 초과하지 않는") | `flip_negated_qualifier` |
| ratio keyed on the wrong noun ("길이는 폭의 2배 이하" asked about 폭) | `ratio_subject_from_topic` |
| clause label from the first heading in the chunk, not the one above the figure (3 of 25 uc7 v2) | `clause_position: before_figure` (also used by probe and uc1) |
| list cut short at a marker the text layer glued onto the previous line ("할 것4. ...") - 10 of 25 uc5 items | `nameset_reject_gaps`, `nameset_join_lines`, `nameset_lead_in_window`, `nameset_heading_for_secondary`, `nameset_skip_terms` |

Also: both verdict tracks take held-out thresholds only (the setting existed but
was never passed to the builder), groups keyed entail and contradict on one
question are dropped (`drop_conflicting`), the verdict builder honours
`reviews.json`, and `build_all` builds every requirement variant.

Yield and composition, v0.5.3 -> v0.5.4 (same corpus, holdout and split):

| track | v053 | v054 | held-out | repeats a trained item |
|---|---:|---:|---:|---:|
| track2 | 389 | 220 (160 numeric / 60 set) | 220 | 32 |
| probe | 400 | 400 | 0 | - |
| uc1 | 159 | 134 | 68 | 26 |
| uc2 | 150 | 150 | 6 | 0 |
| uc4 | 160 | 160 | 160 | 15 |
| uc5 | 116 | 120 | 22 | 0 |
| uc6 v1 / v2 | 788 / 788 | 436 / 426 | all | 0 |
| uc7 v1 / v2 | 126 / 110 | 151 / 135 | 59 / 51 | 0 |

Of the 235 reviewed items, 0 of 27 defective and 0 of 21 ambiguous ids remain
(46 removed by the rules alone, 2 by `reviews.json`); 79 of 187 confirmed ids
remain. Most confirmed items that went were figures the expert accepted as
textually correct but that the stricter rules read as conditions
("바닥면적이 1,000㎡ 미만인 층"), table cells or damaged subjects; these are
deliberate exclusions, not misses. The threshold miner now admits 38-45% of
the v0.5.3 figures (track2 117/309, probe 133/320 on the re-mining test).

## v4.2 — 2026-11-23: held-out items that repeat a trained clause

Sibling standards copy clauses from one another, so a holdout item can ask a
question whose exact text and answer were trained on from another document.
`mark_duplicates.py` (build stage 6) compares every holdout-side item's
normalised question and answer with the probe and the train-split items and
writes `contamination: duplicate_of:<id>`; the aggregate now reports
`by_contamination` (clean / duplicate) next to `by_split`.

| key | track 2 | uc1 | uc4 |
|---|---:|---:|---:|
| v0.5.2 | 38 / 394 | 26 / 100 | 10 / 160 |
| v0.5.3 | 33 / 389 | 19 / 100 | 6 / 160 |

The duplicates do not inflate the closed-book score. On the v053 runs, track 2
numeric items: base clean 0.126 vs duplicate 0.156 (n=277 / 32); after the
v052 SFT arm clean 0.148 vs duplicate 0.094. Open book base 0.942 vs 0.906.
The headline tables will be reported on the clean subset from the next run.

Also in this version, after the external review of 2026-11-23:

- Numeric grading scores the first figure written against the expected unit.
  Before, any unit-bearing figure in the reply could match, so a reply listing
  several candidate values was right if one of them was. The old reading is
  kept as `correct_any`, `hedged` marks replies with more than one distinct
  figure, and `qualifier_match` says whether the direction of the limit
  (이상/이하/미만/초과) stated next to the figure is the keyed one (an unstated
  direction counts as a miss). Re-graded on the stored replies of the paper's
  runs (864 numeric items each, 0.1% of replies cut at the 400-char cap):
  closed-book scores do not move at all; open-book moves at most
  0.957 -> 0.943 (v053cap) and 0.961 -> 0.955 (v053); every other arm moves by
  0.002 or less. Hedged replies are 0-6% open book, 0% closed book.
- Set grading ignores spacing inside an entry and a trailing particle
  (가설 구조물을 = 가설구조물). On the stored replies only ft-dapt-open moves
  (f1 0.594 -> 0.600); the other 20 runs are identical to three decimals.
- Judge replies are read by their first verdict word in either language
  (yes/no/예/네/아니오) instead of `"yes" in reply[:40]`.
- `compare.py` adds a held-out-only table: each metric over items from
  held-out documents that do not repeat a trained item, with the score of
  always giving the most frequent keyed answer beside it (uc6: 0.5, uc4: 0.52,
  uc3 mapping: 'mismatch' 0.88, numeric: 0.04-0.29), and the paired tests
  repeated on that subset.
- `reproduce/snapshot-2026-11/runs/` publishes the 29 run files behind the
  manuscript with per-item scores, replies removed.

## v4.1 — 2026-10-23: SFT comparison on the v053 key

Three LoRA arms on Qwen3-8B, one recipe (r64, 2 epochs, max-len 3072,
effective batch 32), scored on `ground_truth_v053` with
`config_kr_v053_ft.json` (exaone3.5 / glm4 / gemma2 judges). Runner
`training/run_v053_compare.sh`, reports `ground_truth_v053/runs/compare_v053cmp-*`.

| open-book | base | v052 (2,202) | n2202 (v053 2,202) | v053 (12,725) |
|---|---:|---:|---:|---:|
| probe | 0.733 | 0.790 | 0.793 | 0.808 |
| sft | 0.795 | 0.820 | 0.808 | 0.830 |
| uc1 | 0.785 | 0.800 | 0.797 | 0.828 |
| uc4 | 0.931 | 0.956 | 0.944 | 0.725 |
| uc5 | 0.425 | 0.637 | 0.453 | 0.326 |
| uc6 v2 | 0.631 | 0.779 | 0.754 | 0.244 |
| uc7 v2 | 0.718 | 0.673 | 0.754 | 0.736 |

- Closed-book recall flat for every arm (0.02-0.08), as in worked example-1.
- n2202 vs v052 (quality at equal size): mixed. v053 data wins uc7 v2
  (+0.082, sig.) and closed-book uc4 (abstains without a source, 6% -> 96%);
  v052 data wins uc5 (+0.18) and uc6 (+0.06).
- v053 full regresses on uc4/uc5/uc6 open-book. Cause: 2,346 `refusal`
  rows (18.5% of train_star; v052 0.1%) teach "제시된 자료만으로는 확인할 수
  없습니다" as a default. With the source in context the model refuses 60%
  of uc6 v2 and 44% of uc4 items (n2202: 6% / 14%), and drops the JSON
  answer schema uc6 v2 asks for (100% -> 0%). Training loss was lowest
  (0.36 vs 0.44) while these scores fell.
- Next: cap refusal rows near 5% and retrain the full arm.

## v4.0 — 2026-10-20

생성기 v0.5.3으로 재생성한 v053 데이터셋에서 답안키를 새로 빌드했습니다.
`benchmark/config_kr_v053.json`(config_kr.json 상속, generated_dir와 out_dir만
교체)로 빌드하며, v052 키는 그대로 둡니다 — 생성기의 chunk_overlap이 200에서
100으로, 청크 크기가 500/700으로 바뀌어 문항 집합 자체가 다릅니다.

| | v052 | v053 |
|---|---:|---:|
| track1 dapt | 5,320 | 4,714 |
| track2 sft | 394 | 389 |
| track3 vlm | 10 | 12 |
| probe | 400 | 400 |
| uc1 / uc2 | 157 / 150 | 159 / 150 |
| uc3 / uc4 / uc5 | 39 / 160 / 118 | 30 / 160 / 116 |
| uc6 / uc6v2 | 810 / 810 | 788 / 788 |
| uc7 / uc7v2 | 128 / 116 | 126 / 110 |
| 학습 split | 16,866행 | 25,227행 |

검증 7,542문항 전부 통과(source_exists·source_matches·in_holdout·
absent_from_train·in_train). 홀드아웃은 846문서·4,714청크(데이터셋의 17.5%),
IFC는 적격 14개 중 7개.

### 설정에서 조항 패턴을 읽게 바꾼 변경이 두 모듈을 깨뜨려 두고 있었다

v3.9에서 조항 인용 정규식을 설정파일로 옮길 때 `build_probe.py`와
`build_usecases.py`는 `CLAUSE_RE`를 import한 채 `enum_patterns(cfg)`와
`clause_for(cfg, ...)`를 호출하도록 바뀌어, 두 모듈 모두 첫 조항 검색에서
`NameError`로 죽었습니다. v052 키는 윈도 쪽에서 그 변경 전에 빌드돼 있어서
드러나지 않았습니다. import를 맞춰 고쳤습니다 — 동작 변경은 없습니다.

### 검색 전용 문서에서 캔 문항이 오염 실패로 집계됐다

v053은 `doc_routing auto`로 돌려서 일부 문서가 rag_corpus로만 갑니다. 학습
rows가 없는 문서인데 use-case 트랙의 train쪽 문항(356건 중 176건)은
`in_train`을 "학습셋에 있어야 한다"로 검사받아 실패로 집계됐습니다. 전부
출처가 `rag_corpus.jsonl`인 문항이었습니다. 검색 전용 출처면 해당 검사를
not applicable로 두도록 고쳤고, 그 뒤 7,542/7,542 전부 검증됩니다.

## v3.9 — 2026-09-28

생성기 v0.5.2로 코퍼스를 재생성하고 재채점하는 과정에서 드러난 채점기 결함들을
고쳤습니다. 문항 자체는 바뀌지 않았습니다 — holdout을 재사용했으므로 uc1·uc2·
uc4·uc5·uc6·uc7의 문항 id가 이전 판과 100% 같습니다.

### 이미지 트랙에 텍스트 모델을 붙이면 0점이 결과처럼 보였다

uc3와 track3는 렌더 이미지를 함께 보냅니다. 비전 기능이 없는 모델로 채점하면
문항마다 HTTP 400이 돌아옵니다. uc3(39문항)에서는 연속 20회로 실행이 중단되어
이미 채점한 7개 트랙이 함께 날아갔고, **track3(10문항)는 중단 임계 아래여서
중단되지 않고 0.0000으로 기록됐습니다.** 그 0은 점수가 아니라 400 오류율입니다.

이제 이미지를 보내기 전에 서버에 모델 기능을 묻고(ollama `/api/show`의
`capabilities`), 없으면 요청을 보내지 않고 트랙을 건너뛰며 run 파일의
`skipped_tracks`에 이유를 남깁니다. 트랙이 없는 것과 0점을 받은 것을 독자가
구별할 수 있어야 합니다. 서버가 기능 목록을 주지 않으면 막지 않습니다.

비전 모델로 따로 돌린 결과(qwen3-vl:30b):

| 트랙 | n | 점수 | 기준선 |
|---|---:|---:|---:|
| uc3_cross_image | 39 | 0.5897 correct | 0.3846 다수 클래스 |
| track3 mapping | 4 | 0.3083 key_f1 | — |
| track3 nameset | 6 | 0.6915 f1 | — |

설정: `eval.image_capability`(기본 `"vision"`),
`eval.on_missing_capability`(skip / fail / ignore), `eval.capability_timeout`.

### 값이 될 수 없는 열을 0으로 보고하고 있었다

uc6의 `evidence_hit`이 810문항 **전부 정확히 0.0000**이었습니다. 모델은
`["2.3.1.1"]`처럼 근거를 실제로 반환하고 있었습니다.

정답 근거가 **문서 제목**
(`"(공고 제2026-37호)_연결송수관설비의 화재안전기술기준(NFTC 502)"`)인데
지시문은 `"evidence":["조문 id"]`로 **조항 번호**를 요구하고, 모델에게 보여주는
것은 조문 본문뿐이라 제목을 알 방법이 없습니다. 교집합이 구조적으로
불가능했습니다. uc6 문항의 `clause`가 전부 비어 있어 빌더가 제목으로 떨어집니다.

경로가 하나 더 있었습니다 — `_mean_scores`가 `p["score"].get(m, 0.0)`으로
결측 키를 0으로 채워, "이 문항에서는 측정 불가"가 "0점"이 되고 있었습니다.

고친 내용:

- `grade_verdict` — 정답 근거가 모델에게 보여준 지문 안에 실제로 등장할 때만
  `evidence_hit`/`grounded`를 냅니다. 810문항 중 **12건**이 해당하고 나머지는
  열 자체를 내지 않습니다. 설정 `usecases.uc6_verdict.evidence_scoring`
  (auto / always / never).
- `_mean_scores` — 해당 지표를 가진 문항만으로 평균을 내고, 전체보다 적으면
  `{지표}_n`으로 분모를 남깁니다.

### uc6은 조문을 읽는지 재지 않는다

조문을 빼면 모든 트랙이 0.45~0.87 떨어지는데 uc6만 0.0148입니다.
짝지은 810문항 McNemar **chi2=0.340, p=0.560**(open만 정답 184, closed만 정답
172). CI도 겹칩니다(open [0.377, 0.444], closed [0.362, 0.429]).

| 트랙 | open | closed | 낙폭 |
|---|---:|---:|---:|
| uc2_rebar_spec | 0.9667 | 0.1000 | −0.8667 |
| track2_sft | 0.9500 | 0.1406 | −0.8094 |
| probe | 0.9281 | 0.1125 | −0.8156 |
| uc1_safety | 0.9294 | 0.1529 | −0.7765 |
| uc4_faithfulness | 0.9062 | 0.1375 | −0.7687 |
| uc7_requirement | 0.7109 | 0.0234 | −0.6875 |
| uc5_incident | 0.4572 | 0.0107 | −0.4465 |
| **uc6_verdict** | 0.4136 | 0.3951 | **−0.0148** |

모델이 조문을 무시하는 것은 아닙니다 — 응답 분포는 바뀝니다(contradict 55%
→ 47%, entail 15% → 29%). 바뀌되 정확도가 오르지 않는다는 것이 결론입니다.
임계값 비교를 수행하지 않습니다.

**두 조건 모두 상수 분류기(0.500)보다 낮습니다.** uc6은 entail 405 /
contradict 405 균형입니다.

| | contradict | entail | 종합 |
|---|---:|---:|---:|
| open | 0.600 | 0.220 | 0.414 |
| closed | 0.486 | 0.304 | 0.395 |

원인 둘은 분리됩니다. 응답 스키마가 정답 키에 없는 `neutral`과 `null`을
제시하고, 모델이 open에서 33%를 거기에 씁니다 — 항상 오답입니다. 실제로 판정한
문항만 보면 정확도 0.614로 우연 위입니다. 나머지는 클래스 편향입니다.

`grade_verdict`에 `off_vocab`을 추가해 둘을 나눠 셉니다(open 0.0778,
closed 0.0198). 키에 쓰이는 라벨은 `usecases.uc6_verdict.keyed_verdicts`로
설정합니다.

uc6은 텍스트 문항 2,317건 중 810건이므로 이를 포함한 종합 수치는 끌려 내려갑니다.
**uc6 점수는 0이 아니라 0.500을 기준으로 읽어야 합니다.**

### 문장 정답지에는 판정 패널이 필요하다 — 유사도로는 안 된다

uc7을 두 조건에서 비교하면 판정 패널이 하는 일이 드러납니다.

| | semantic | figure | covered | supported | grounded | 판정 일치도 |
|---|---:|---:|---:|---:|---:|---:|
| open | 0.8320 | 0.8828 | 0.7969 | 0.7812 | 0.7109 | 0.918 |
| closed | 0.6538 | 0.0469 | 0.0703 | 0.0547 | 0.0234 | 0.974 |

closed에서 임베딩 유사도는 0.654를 보고하는데 실제로 요건을 진술한 비율은
0.023입니다 — **28배 과대평가.** 값싼 대안(코사인 유사도 단독)을 썼다면
문장 성능을 0.65로 보고했을 것입니다. 모델은 맞는 주제에 관한 문장을 쓰되
요건을 진술하지 않는데, 이것이 키워드나 임베딩 점수가 볼 수 없는 실패입니다.

### v3.8 match_mode 수정의 전량 측정치

v3.8은 35문항 표본으로 +0.1511(uc1) / +0.0696(track2)을 보고했습니다. 같은
문항을 전량 재채점한 값입니다(8월 run은 옛 채점기, 문항 id는 동일).

| 트랙 | 유형 | v0.4 | v0.5.2 | 차이 |
|---|---|---:|---:|---:|
| uc1_safety | nameset | 0.4726 | 0.6764 | **+0.2038** |
| track2_sft | nameset | 0.5869 | 0.7330 | **+0.1461** |
| uc5_incident | nameset | 0.4683 | 0.4572 | −0.0111 |
| track2_sft | numeric | 0.9437 | 0.9500 | +0.0063 |
| uc1_safety | numeric | 0.9412 | 0.9294 | −0.0118 |
| uc2_rebar_spec | numeric | 0.9667 | 0.9667 | 0.0000 |
| uc4_faithfulness | faithfulness | 0.9125 | 0.9062 | −0.0063 |

표본보다 큽니다. uc5가 움직이지 않는 것이 예상대로입니다 — v0.4에서 이미
fuzzy였던 유일한 트랙입니다.

**`grade_numeric` 단위 기반 탐색 수정은 이 트랙들에서 측정되지 않습니다**
(uc2 0.0000, uc1 −0.0118, track2 +0.0063). 앞서 산문 답변 표본에서 관찰한
개선은 이 트랙들의 짧은 수치 답변에는 해당하지 않습니다. 문항이 동일하므로
이 표의 어느 값도 v0.5.2 데이터 때문이 아닙니다.

### rag recall이 도달 불가능한 정답을 분모에 넣고 있었다

`cb.py rag`가 다섯 트랙 평균 0.1915로 closed-book(0.1966)과 사실상 같았습니다.
검색기 문제가 아니라 코퍼스 문제였습니다.

검색 대상은 `track1_dapt.jsonl`(holdout 청크 5,320)인데, 문항은 오염선 양쪽에서
캡니다. **문항 절반은 정답이 나온 청크가 코퍼스에 아예 없습니다.** 어떤 검색기도
가져올 수 없는 것을 분모에 넣고 있었습니다.

| 트랙 | 정답이 코퍼스에 | recall@10 | 있을 때 recall |
|---|---:|---:|---:|
| uc4_faithfulness | 1.000 | 0.356 | 0.356 |
| uc1_safety | 0.637 | 0.197 | 0.310 |
| uc7_requirement | 0.570 | 0.258 | 0.452 |
| uc5_incident | 0.186 | 0.068 | 0.364 |
| uc2_rebar_spec | 0.047 | 0.013 | 0.286 |
| **전체** | **0.508** | 0.191 | **0.362** |

uc2의 raw recall 0.013은 상한이 0.047입니다. 정답이 있을 때로 조건화하면
모든 트랙이 0.29~0.45로 모입니다 — raw 열이 가리고 있던 일관된 수치입니다.

`rag_baseline.py`가 이제 `gold_in_corpus`와 `recall_given_present`를
`recall_at_k`와 함께 기록합니다.

점수는 트랙이 아니라 커버리지를 따라갑니다.

| 트랙 | 커버리지 | closed | rag | open | 격차 회복 |
|---|---:|---:|---:|---:|---:|
| uc4_faithfulness | 1.000 | 0.1375 | 0.3937 | 0.9062 | 33% |
| uc1_safety | 0.637 | 0.0828 | 0.2566 | 0.8134 | 24% |
| uc7_requirement | 0.570 | 0.0234 | 0.1562 | 0.7109 | 19% |
| uc5_incident | 0.186 | 0.0107 | 0.0105 | 0.4572 | 0% |
| uc2_rebar_spec | 0.047 | 0.1000 | 0.0800 | 0.9667 | 음수 |

정답이 코퍼스에 있으면 검색이 closed-open 격차의 1/5~1/3을 회복하고, 없으면
아무것도 못 하며 오히려 약간 해롭습니다 — 무관한 지문 10개는 없느니만 못합니다.

v0.5.2가 `both`·`retrieve` 문서를 담은 22,347청크 검색 코퍼스를 새로 만듭니다.
배포 환경이 실제로 검색할 대상은 그쪽입니다. 베이스라인을 그리로 돌리는 것은
설계 변경이라 todo에 남겼습니다.

### uc6 정답지를 고쳤다 — 원본은 어려운 문항이 아니라 망가진 문항이었다

위 세 결함은 문항이 묻는 내용이 아니라 쓰인 방식의 문제라 고칠 수 있습니다.
`uc6_verdict_v2`가 같은 임계값 810건을 다시 만듭니다.

| 결함 | 측정 | 수정 |
|---|---|---|
| 질문이 주제를 말하지 않음 | 지문에 같은 단위 수치 2개 이상 **58%** | `subject`를 질문에 반영(받침으로 조사 선택, 조문 표지 제거) |
| 키에 없는 판정을 스키마가 제시 | 응답의 **33%** | `verdicts_offered`로 제한 |
| 근거 키가 문서 제목 | 810건 중 **12건**만 측정 가능 | clause가 있을 때만 evidence 요구 |

같은 250문항으로 맞춘 비교:

| 문항 | qwen3:8b | llama3.3:70b |
|---|---:|---:|
| 원본 | 0.3960 | 0.5320 |
| 수리 | **0.6600** | **0.6200** |
| 차이 | **+0.264** (p<0.0001) | **+0.088** (p=0.016) |

전량 810문항에서 qwen3:8b는 0.4136 → **0.6840**입니다.

**원본은 망가진 문항이었습니다.** 70B 모델이 0.5320 — 상수 분류기 0.500에 잡음을
더한 값입니다. 모델 크기로 넘을 수 있는 문항이 아니었습니다.

**원본이 재던 것은 능력이 아니었습니다.** 원본에서는 두 모델 차이가 유의하고
(p=0.0017, 큰 쪽 우세) 수리 후에는 사라집니다(p=0.337). 차이의 정체는 기권이었고
— 8b 0.257 대 70b 0.056 — 수리 후 0.101과 0.016으로 내려오며 함께 없어집니다.

주제를 넣어 쉬워졌을 가능성을 확인했습니다. 임계값이 주제에 들어간 것은 810건 중
6건(0.7%, 전부 `2급`의 "2" 같은 우연), 한정어는 0건, 주제 길이 중앙값 9자입니다.

원본 `uc6_verdict`는 남겨 두어 수리 효과를 계속 측정할 수 있습니다. 둘은 서로
비교 대상이 아닙니다.

설정: `usecases.uc6_verdict_v2`의 `name_subject`, `verdicts_offered`,
`ask_evidence`.

### 판정 패널 크기가 상한에서 잘리지 않고 있었다

`preferred_panel`이 경고만 하고 후보를 자르지 않아, 설치된 모델이 하나 늘면
패널이 3인에서 4인이 되고 판정 규칙이 **2/3에서 3/4로 바뀌며 2-2 동률이
부결**됩니다. 모델을 하나 받았다고 모든 문장 점수가 달라지면 안 됩니다.

이제 상한에서 자르고 초과분은 "사용 불가 판정자의 대체재"로 로그에 남깁니다.
`judges.candidates` 기본 순서를 설치된 가장 큰 모델(`llama3.3:70b`) 우선으로
바꿨습니다 — qwen 계열이 아니라 대상 모델과 혈통이 겹치지 않습니다.

### rag uc6 표본이 추론을 뒤집었다

uc6이 정답 조문에 반응하지 않으니 검색 조문에도 반응하지 않으리라 보고 810건
대신 150건만 돌렸습니다. **틀렸습니다.**

| 조건 | correct | abstained | off_vocab |
|---|---:|---:|---:|
| open | 0.4136 | 0.257 | 0.078 |
| closed | 0.3951 | 0.221 | 0.020 |
| rag (150) | **0.2400** | **0.393** | 0.147 |

검색은 uc6을 그대로 두지 않고 더 나쁘게 만듭니다 — closed보다 0.155 낮습니다.
이 트랙의 recall@10은 0.0으로, 150문항에서 정답 청크를 하나도 못 가져왔습니다.
무관한 지문 10개가 기권을 39%로 밀어 올립니다. uc5·uc2가 낮은 커버리지에서
보인 것과 같은 현상이 가장 강하게 나타난 경우입니다.

### track1 perplexity — 대조군

`Qwen/Qwen3-8B`로 holdout 청크를 재면 **7.5677**(토큰 가중, 청크 중앙값 7.7534),
v0.4는 7.5887입니다. 청크가 5,320 대 5,381로 거의 같으니 움직이지 않는 것이
정상입니다.

`cb.py ppl`은 ollama가 아니라 transformers로 가중치를 로드하므로 HF 저장소
id가 필요합니다(`Qwen/Qwen3-8B`). ollama 태그(`qwen3:8b`)를 넘기면 즉시
실패합니다.

### track_files 사설 복사본 — 세 번째

`volatility.py`가 출력 폴더를 글롭해 트랙을 자체 매칭하고 있었습니다. `rag`와
`verify`에서 같은 이유로 두 번 고친 결함이고, 이번에는 기본 `--tracks`에 uc7이
없어 분류에서 빠져 있었습니다.

`TRACK_FILES`와 `track_files()`를 `evaluate.py`에서 `common.py`로 옮기고
`evaluate`는 재수출만 합니다. 이제 세 명령이 같은 목록을 봅니다.
분류 대상 2,189 → **2,356문항**(uc7 128, uc3 39 추가). 기존 문항의 분류 결과는
바뀌지 않았습니다.

### 트랙 이름 오타가 12분 뒤에 터지던 것

`--tracks uc1`(실제 등록명은 `uc1_safety`)이 `KeyError`로 끝났는데, 앞선 트랙을
12분 채점한 뒤 해당 반복에서였습니다. run 파일은 마지막에 쓰이므로 그 작업이
전부 날아갔습니다. 이제 첫 요청 전에 이름을 대조하고 아는 이름 목록과 함께
즉시 종료합니다.

`cb.py`도 함께 고쳤습니다 — `SystemExit("메시지")`를 `int()`에 넣어
`ValueError`로 이유를 묻고 있었습니다. 어느 모듈에서든 터질 수 있던 버그입니다.

### 가변 항목 설정화

이슈를 고칠 때 값이 바뀔 수 있는 부분을 코드에 박지 않는다는 원칙을 적용했습니다.
**기본값은 전부 기존 동작과 같습니다** — volatility 2,356문항 분포와 uc7 채굴
128문항·split 73/55가 변경 전후 동일함을 확인했습니다.

| 설정 | 키 |
|---|---|
| `eval` | `image_capability`, `on_missing_capability`, `capability_timeout` |
| `judges` | `candidates`, `min_panel`, `preferred_panel`, `exclude_same_family`, `family_aliases` |
| `volatility` | `tracks`, `exclude_tracks`, `rules.*` (정규식 5종·단위 목록·스캔 길이) |
| `usecases.uc6_verdict` | `keyed_verdicts`, `evidence_scoring` |
| `usecases.uc7_requirement` | 정규식 5종, 길이·쉼표 상한, `sources` |

`volatility.rules`와 uc7 채굴 규칙은 전부 한국 규정 전용 정규식이라(`개정|고시`,
`할 것|하여야`, `별표|별지`, 단위 `㎡·톤·층`) 다른 관할·도메인으로 옮길 때
반드시 바뀌는 지점입니다. 잘못된 정규식은 로그로 보고하고 기본값으로
되돌아갑니다 — 오타 하나가 조용히 벤치마크를 재분류하면 안 됩니다.

### 아직 고치지 않은 것

- uc6 정답 키가 `neutral`을 쓰지 않는데 응답 스키마는 제시합니다. 키에 넣든
  스키마에서 빼든 결정이 필요합니다.
- uc6 `answer_evidence`가 문서 제목이라 모델이 만들 수 없습니다. 조항 id로
  바꾸거나 문서명을 프롬프트에 넣어야 `evidence_hit`이 측정 가능해집니다.
- 개정 노출도 규칙은 여전히 검증되지 않았습니다. 생성기의 독립적인 라우터와
  raw 89.4% 일치하지만 Cohen's kappa는 **0.016**으로, 기저율을 걷어내면
  우연 수준입니다. 두 분류기는 서로 다른 것을 잽니다 — 생성기는 문서 제목·
  메타데이터로 "이 문서가 개정형인가"를, 규칙은 문항 내용으로 "이 답이 개정으로
  바뀌는가"를 판정합니다.

## v3.8 — 2026-09-26

### nameset 채점 모드가 트랙마다 어긋나 있던 것 수정

uc1과 uc5의 nameset 정답은 둘 다 조문 각 호를 통째로 옮긴 산문입니다. 길이
분포가 사실상 같은데도 uc5만 fuzzy였고, uc1·track2_sft·probe는 `match_mode`가
없어 기본값 exact로 떨어졌습니다.

| 파일 | 문항당 평균 정답 길이 중앙값 | 10자 미만 비율 |
|---|---:|---:|
| track3_vlm | 7.2자 | 1.00 |
| probe_trained | 25.5자 | 0.07 |
| uc5_incident | 26.0자 | 0.04 |
| track2_sft | 27.7자 | 0.04 |
| uc1_safety_qa | 29.0자 | 0.07 |

짧은 고유명(vlm)과 조문 산문(나머지)이 뚜렷이 갈립니다. 호출부마다 리터럴을
박는 대신 `common.nameset_match_mode()`가 정답 자체에서 모드를 파생하도록 하고,
nameset 문항을 만드는 다섯 지점이 모두 이를 호출합니다. 기존 문항 파일에는
소급 적용했습니다(334건 변경).

동일 응답을 두 모드로 채점한 결과(qwen3:8b, open book, uc1 nameset 30문항):

| 트랙 | n | 이전 (전부 exact) | 이후 (선언된 모드) | 차이 |
|---|---:|---:|---:|---:|
| uc1_safety | 35 | 0.4695 | 0.6206 | **+0.1511** |
| track2_sft | 35 | 0.6650 | 0.7346 | **+0.0696** |

uc1이 더 크게 움직인 것은 산문 정답 비중이 높기 때문입니다(72문항 중 64건이
fuzzy로, sft는 75건 중 69건). v3.1에서
"80% 목표 대비 격차는 uc1 nameset(0.415) 하나"라고 적은 그 격차의 상당 부분이
모델이 아니라 채점기였습니다. **이전 run과 nameset 점수를 직접 비교할 수
없습니다.**

### 채점기 레지스트리

`evaluate.py`의 if/elif 사슬을 `GRADERS` 표로 바꿨습니다. 항목은 (채점 함수,
원문 필요 여부)이고, 새 `eval_type` 추가가 표에 한 줄 넣는 일이 됩니다. 기존
다섯 종의 채점 결과는 바뀌지 않습니다.

### 개정 노출도 분류 (cb.py volatility)

문항이 "개정되면 답이 바뀌는" 종류인지 규칙으로 분류합니다. 문서 제목의
개정·고시·제정·시행과 고시번호, 별표 여부, 수치·한정어 유무, 정의문 여부를
각각 독립 신호로 기록해 사람이 출처와 대조할 수 있게 했습니다.

| | 문항 | 비중 |
|---|---:|---:|
| volatile | 1,321 | 60.3% |
| stable | 50 | 2.3% |
| unknown | 819 | 37.4% |

stable이 2.3%라는 것이 이 코퍼스의 성격입니다 — 대부분이 개정 주기를 타는
고시·기술기준이고, 정의·원리 문항은 드뭅니다. unknown 37.4%는 제목에 개정
표지가 없는 문서들로, 규칙만으로는 판정하지 않고 남겨둡니다. LLM 판정은
별도 단계이며 수작업 라벨로 검증하기 전에는 신뢰하지 않습니다.

아직 점수 보고를 분리하지는 않았습니다. 분류 필드를 문항에 심기만 했고
(`volatility`, `routing`, `volatility_basis`, `volatility_rules`),
eval/rag 출력의 분류별 소계는 다음 작업입니다.

### 판정자 계열 편향: 측정하고 코드로 배제

문장형 채점기에 LLM 판정을 쓰려면 판정자를 골라야 하는데, 피시험 모델이 전부
qwen 계열이라 같은 계열로 채점하면 자기 채점이 됩니다. 실제로 있는지 쟀습니다.
두 계열 답변자가 같은 문항에 답하고 두 계열 판정자가 같은 텍스트를 채점한
결과('뒷받침됨' 통과율, n=15, uc5, open book):

| 판정자 | qwen3:8b 답변 | glm4:9b 답변 | 자기계열 우대 |
|---|---:|---:|---:|
| qwen3:14b | 0.53 | 0.27 | **+0.27** |
| glm4:9b | 0.20 | 0.20 | +0.00 |

glm4가 두 답변을 동점으로 본 같은 텍스트를 qwen3:14b만 자기 계열에 0.27 높게
줬습니다. 답변 품질 차이라면 glm4도 따라갔어야 합니다. 다만 glm4는 둘 다
0.20만 통과시키는 엄격한 판정자라 바닥 효과 가능성이 있고, n=15입니다.

`kcbench/judges.py`를 추가해 계열 배제를 코드로 강제했습니다. 이름을 바꾼
파인튜닝(`qwen3-sft`, `qwen3-dapt`)도 qwen으로 잡히고, 패널이 2 미만이면
provisional로 표시합니다. 프롬프트 극성도 여기 고정했습니다 — 부정형으로
물으면 전 조건 0.00으로 무너지는 것을 측정했기 때문입니다.

판정자가 `glm4:9b` 하나뿐이면 패널이 성립하지 않아 한국어 네이티브 독립 계열
`exaone3.5:7.8b`를 추가했습니다.

### 문장형 채점기 (`eval_type: sentence`)

추출형 채점기 다섯으로는 정답이 문장인 경우를 잴 수 없어, 문장 정답을 nameset에
욱여넣고 문자열로 맞춰 왔습니다. 네 값을 보고합니다 — `semantic`(bge-m3 코사인),
`covered`(내용 완비), `supported`(뒷받침됨), `grounded`(둘 다). `covered`와
`supported`는 nameset의 recall/precision을 문장에 대해 물은 것입니다.

3인 독립 패널(exaone3.5 + glm4 + gemma2), 정답을 아는 세 조건, n=8:

| 조건 | semantic | covered | supported | grounded |
|---|---:|---:|---:|---:|
| 정상 패러프레이즈 | 0.883 | 0.88 | 0.62 | **0.62** |
| 앞 절반만 | 0.798 | 0.00 | 0.12 | **0.00** |
| 없는 조항 추가 | 0.809 | 0.62 | 0.00 | **0.00** |

`semantic`이 0.883/0.798/0.809로 세 조건을 못 가른다는 것이 중요합니다.
임베딩만으로는 누락도 날조도 잡히지 않으며, 코사인은 주제가 다른 오답(0.461)을
거르는 데만 유효합니다.

판정자 수도 측정으로 정했습니다. 2인(exaone + glm4)일 때는 과반이 만장일치가
되어 정상 패러프레이즈조차 `supported` 0이 나왔습니다. gemma2:9b를 넣어 3인으로
만든 뒤 0.62로 회복했습니다. 2인 패널이면 경고가 나갑니다.

**정상 답의 38%를 틀렸다고 봅니다**(grounded 0.62). 이 오탐률은 지표와 함께
보고해야 하고, n=8이라 임계값 확정용 수치가 아닙니다.

### volatility 소계와 판정 패널 기록

`by_volatility`가 트랙마다 나옵니다. 하위 집계가 이미 선언형이라 필드 이름
추가로 끝났습니다. `run_meta`에는 패널 구성, 배제된 계열, provisional 여부가
남습니다 — `grounded`는 답변에 대한 주장인 만큼 패널에 대한 주장이기도 합니다.

정적 레지스트리(`GRADERS`)와 실행시점 바인딩(`graders_for`)을 나눴습니다.
허용되는 판정자가 피시험 모델에 따라 달라지므로, 패널이 필요한 유형만 실행
시점에 묶입니다.

### 기록 누락분: 브라우저 뷰 (09-18 ~ 09-20)

`cb.py webview`가 5커밋으로 들어왔는데 여기에 적히지 않았습니다. 이 문서의
규칙이 "측정으로 뒷받침된 변경"이라 성능 수치가 없는 기능은 대상이 아니지만,
벤치마크를 실행하는 경로가 하나 늘어난 것은 남겨둘 일입니다. 같은 `cb.py`
명령을 호출해 결과 파일을 읽어 그리는 구조라, 화면의 숫자가 CLI와 어긋날 수
없습니다.

## v3.7 — 2026-09-13

### 판정 트랙(uc6_verdict) 신설: 810문항

기존 트랙은 전부 QA라 판정 성능을 잴 수 없었습니다. 협력사 평가에서
"verdict 트랙을 라벨 스키마와 맞추면 학습 데이터와 벤치마크가 한 번에
정렬된다"는 지적을 받아 신설했습니다.

기존 문항이 이미 `answer_value`와 `qualifier`를 들고 있어, 측정값을 하나
생성하면 적합 여부가 규칙으로 결정됩니다. 정답을 사람이 쓰지 않아도 되는
것은 다른 트랙과 같습니다.

| | 값 |
|---|---:|
| 문항 | 810 |
| entail / contradict | 405 / 405 |
| split | 전부 holdout |
| 라벨 불일치 | 0 |
| 출처 | track2_sft 640, uc1_safety 170 |

적합과 부적합을 1대1로 맞췄으므로 한쪽으로만 답하면 0.5가 나옵니다.
채점은 `correct`(판정), `evidence_hit`(근거 인용), `grounded`(둘 다),
`abstained`(기권)로 나눕니다. 판정만 맞고 근거가 틀린 응답을 걸러내기
위한 것이며, 보고 지표는 `grounded`입니다.

응답 형식은 m1_model 출력 계약(`answer`/`answerable`/`verdict`/`value`/
`evidence`)과 동일합니다.

### 구조화 answer 필드 채점

응답에 JSON 객체가 있으면 문자열 전체가 아니라 해당 필드를 채점합니다
(`eval.structured_answer`, 기본 켜짐).

기존 방식은 응답의 첫 숫자를 뽑는데, 추론 모델에서는 사고 과정에 인용된
숫자가 먼저 나옵니다. qwen3:30b-a3b가 0.284로 측정됐다가 0.950으로
재측정된 것이 같은 원인이었습니다.

| 응답 유형 | 전 | 후 |
|---|---|---|
| thinking + JSON | 오답 | 정답 |
| JSON만 | 정답 | 정답 |
| 산문형 | 기존과 동일 | 기존과 동일 |

객체가 없는 응답은 그대로 통과시키므로 산문으로 답하는 모델의 점수는
변하지 않습니다.

### 이미지 경로 기준 명시

`vlm`, `uc3` 문항의 `images` 경로가 `corpus_dir`이 아니라 `generated_dir`
기준이라는 점이 문서에 없었습니다. 협력사에서 "이미지가 저장소에 없어
실행 불가"로 보고했으나, 실제로는 56개 전부 `generated_dir` 아래에
있었습니다. 이미지가 없을 때 오류 없이 전부 오답 처리되는 동작은
개선 대상으로 남겨둡니다.

## v3.6 — 2026-08-25

### torch 전환 (cu128 -> cu130): 학습 3.2배

GB10은 sm_121인데 torch 2.11+cu128은 sm_120까지만 담고 있어 커널이 호환 경로로
돌고 있었습니다. aarch64 + CUDA 13.0 드라이버라 cu130 인덱스의 torch 2.13.0으로
격리 venv(`~/venvs/cu130`) 구성.

| | cu128 | cu130 |
|---|---:|---:|
| arch_list에 sm_121 | 없음 | 없음(sm_110 추가) |
| bf16 8192^3 matmul | 10.9 TFLOPS | **95.1** |
| 실제 LoRA 학습 | 93.6 tok/s | **298** |

`arch_list`는 오해를 부르는 지표였습니다 — sm_121 큐빈이 없어도 CUDA 13.0
cuBLAS가 GB10에서 제대로 동작합니다. 실측이 아니었으면 "미지원"으로 잘못 접을
뻔했습니다. 비교가능성 검증: 같은 200청크 ppl이 7.2364(구) vs 7.2377(신),
차이 0.018% — 기존 base/v1/v2/v3 점수 전부 유효, 재기준선 불필요.

학습 스크립트는 `KCBENCH_PY` 환경변수로 인터프리터를 받게 바꿔 롤백이 변수 하나.
새 venv에 requests/sentencepiece/protobuf가 없어 두 번 멈춤 — 체인이 산출물
존재 시 건너뛰게 돼 있어 학습 재실행 없이 이어짐.

### 루프 4턴: hard-negative 기권 쌍 판정 — 반증

가설: v3의 기권 회복 실패는 쉬운 부정예(무관 문서 조문)로 훈련해서다. 교체
조문을 같은 문서에서 뽑으면(`--hard-negatives`) 전이될 것.

결과는 반대. 기권 0.750 -> **0.688** (v3 대비 p=0.035, base 대비 p=0.005),
대조군 정답 0.988 -> 0.938, ECE 0.281 -> 0.349 (캠페인 최초 보정 악화).

세 가지 거절 레시피 — 없음 0.925 / 쉬운 부정예 0.750 / 어려운 부정예 0.688 —
이고 학습 안 한 base가 0.950으로 최고. 기권은 훈련으로 심는 기술이 아니라
base가 이미 가진 것을 도메인 파인튜닝이 깎는 것으로 보이며, 직접 겨냥할수록
더 깎입니다. "이 조문엔 없다"를 가르치면 판단이 아니라 얼버무림을 배우는 듯 —
대조군 정답과 ECE가 함께 나빠진 것이 그 흔적.

배포 권고는 v1 유지(기권 0.925, 4개 중 최저 비용).

## v3.5 — 2026-08-24

### 루프 3턴: v3 (패러프레이즈 + 기권 쌍) 판정

32,080쌍(패러프레이즈 7,692 + 기권 1,920 + enum 892 확장), 2,004 step, 동일 6-run.

| 지표 | base | v1 | v2 | v3 | 3턴 판정 |
|---|---:|---:|---:|---:|---|
| probe closed | 0.147 | 0.153 | 0.128 | 0.156 (p=0.78) | 패러프레이즈 **실패** — SFT측 주입 3연속 무효, 결론 확정 |
| nameset open | 0.587 | 0.379 | 0.491 | 0.459 | v2 수준 유지 |
| uc4 기권(교체) | 0.950 | 0.925 | 0.750 | 0.750 | 기권 쌍 **실패** — 쉬운 부정예(무관 문서)로 훈련한 거절이 어려운 부정예(동일 코퍼스 유사 조문)에 전이 안 됨 |
| uc4 대조 정답 | 0.875 | 0.938 | 0.938 | **0.988** | 최고치 |
| ECE | 0.641 | 0.320 | 0.286 | **0.281** | 3턴 연속 개선 |

부수 관찰: ECE 런의 self-consistency 8표결 정확도가 0.191로 그리디(0.156)보다
높음 — 다수결 디코딩이 이 과제에서 +3.5%p.

결론: 이 파이프라인은 "주어진 것을 다루는 능력"(보정·독해·근거 있는 답변)은
확실히 개선하고 "아는 것"은 못 바꿨다. 남은 지렛대는 DAPT측(원문 패러프레이즈
증강, 에폭 증가) 또는 어댑터 용량. 기권 쌍의 다음 처방은 hard negative — 같은
문서의 인접 조문을 교체 소스로 쓸 것. 배포 관점 최선은 여전히 v1.

## v3.4 — 2026-08-22

### 루프 2턴: 증강 데이터 SFT(v2) 판정

augment_sft.py(closed 변형 5,946 + enum 637 = 22,249쌍)로 stage 2만 재학습,
DAPT 어댑터 재사용, 동일 디코딩 6-run.

| 지표 | base | v1 | v2 | 판정 |
|---|---:|---:|---:|---|
| probe closed | 0.147 | 0.153 | 0.128 | closed 변형 **반증** — 회수 주입 실패 |
| 홀드아웃 closed | 0.147 | 0.156 | 0.153 | 불변 |
| nameset open F1 | 0.587 | 0.379 | 0.491 | enum 쌍 **입증** +0.112 유의 |
| uc1 nameset open | 0.473 | 0.325 | 0.416 | +0.092 유의 |
| uc4 기권(교체) | 0.950 | 0.925 | **0.750** | **트레이드오프 발견** p=0.0005 |
| ECE | 0.641 | 0.320 | 0.286 | 추가 개선 |

핵심 발견: 기억으로 답하기를 가르치면 근거 없는데도 답하기를 같이 배운다 —
closed-book 혼합은 기권 쌍 없이는 안전성 순손실. 사실 회수는 표현 다변화
증강(사실당 다수 패러프레이즈) + DAPT 패스 증가가 다음 후보. enum은 유지·증량.

## v3.3 — 2026-08-20

### 잔여 트랙 실측 (2026-08-21) — uc·ECE·selfcheck

전부 동일 디코딩(think off, temp 0; ECE/selfcheck 샘플링은 temp 0.7).

**ECE**: base 0.641 → SFT 0.320 (Brier 0.554 → 0.226). base는 정확도 13%에
평균 확신 78% — 같은 오답을 샘플마다 반복. SFT는 모르면 샘플이 갈려 확신이
45%로 내려옴. 지식 주입은 실패했지만 보정은 절반으로 개선 — 이번 라운드 유일한
큰 폭 개선.

**uc 트랙**: uc4 기권 보존(교체 0.95→0.925, 대조 정답 0.875→0.938, p=0.51),
uc5 +0.096 유의 [+0.03,+0.17] (fuzzy 채점이라 산문형 단답과 궁합), uc1 open
nameset -0.148 유의 (sft 트랙과 동일한 나열 저하), closed numeric은 uc1 +5.9pp
p=0.30 / uc2 +2pp p=0.58 — 방향은 좋으나 잡음.

**selfcheck 검증 — 정직한 실패**: separation 0.026. 오답의 61%가 불일치도 0.2
이하로 "일관되게" 틀림. 일관성 기반 탐지의 전제(지어낸 건 매번 다르다)가 이
모델에선 깨짐 — ECE가 잰 확신형 환각과 동일 현상. flag_precision 계산에서
미채점 항목을 정답 취급하던 버그도 수정(0.469 → 채점 항목만으로 0.859 = 기저
오답률과 동일, 즉 무작위 선별과 같음).

### think 옵션

SFT 체크포인트(enable_thinking=False로 학습)가 ollama에서 답을 전부 `thinking`
필드에 흘려 무응답으로 채점됐습니다. 원인은 서빙 형식: think 옵션을 명시하지
않으면 서버가 빈 think 블록을 미리 채워주지 않아, 학습 형식과 어긋납니다.
`eval.think` 설정과 `--think {on,off}` 플래그를 추가했고, 값은 run 메타와
체크포인트 헤더에 기록됩니다. 부수 효과로 think off에서는 채점이 문항당 95초 →
약 1초.

측정 주의: think 설정이 다른 run은 비교 불가. base 재기준선을 think off로 다시
잡았습니다(closed numeric 0.169 → 0.147).

### nameset 채점기의 형식 편향 수정

SFT 모델의 open-book nameset F1이 0.000으로 나왔는데, 응답을 보니 정답 항목들을
쉼표로 한 줄에 나열하고 있었습니다. `_lines()`가 줄바꿈만 분리해 형식을 채점한
것. 단일 행이고 쉼표가 있으면 쉼표로 분리하는 폴백을 넣었습니다. 다중 행 파싱은
불변이라 기존 base 점수는 영향 없음(재채점으로 확인: base open nameset 0.587
유지). 수정 후 SFT open nameset 0.000 → 0.379.

같은 날 compare가 새 `_ci95` 리스트 필드에서 깨지는 것도 수정(스칼라만 비교).

### stage 2 (SFT) 판정 — 동일 디코딩 6-run

| | base | DAPT+SFT | 유의성 |
|---|---:|---:|---|
| probe numeric closed | 0.147 | 0.153 | p=0.89 잡음 |
| sft numeric closed | 0.147 | 0.156 | p=0.78 잡음 |
| sft numeric open | 0.944 | 0.959 | p=0.18 잡음 |
| sft nameset F1 open | 0.587 | 0.379 | **-0.21 [-0.29,-0.12] 유의** |

결론: stage 2는 stage 1이 망가뜨린 답변 형식을 복구했고(무응답 43%→0%),
closed-book 지식은 추가하지 못했으며, 유일한 유의 효과는 음수 — open-book
목록 나열이 -21%p (P 0.36 / R 0.41, 짧은 단답 위주 지시쌍이 가르친 결과로
추정). 파이프라인 재작업 필요: LoRA rank, stage 1 에폭 수, 지시쌍 출력 길이.

## v3.2 — 2026-08-18

### 진입점 정리

최상위에 파이썬 파일 15개가 평평하게 놓여 있어서, 저장소를 처음 여는 사람이 무엇부터
실행해야 하는지 알 수 없었습니다. 모듈을 `corpusbench/` 패키지로 내리고 최상위에는
`cb.py` 하나만 남겼습니다.

```
cb.py build | holdout | tracks | probe | usecases | split | verify
cb.py eval | ppl | compare | matrix
cb.py triage | review | export
```

바뀐 것은 배치와 호출 방식뿐이고 로직은 그대로입니다. 세 곳을 손봤습니다:

- `common.py` 의 `HERE` 는 모듈 위치가 아니라 **config.json 과 data/ 가 있는
  디렉터리**를 가리켜야 합니다. 패키지로 내리면서 한 단계 위로 올렸습니다. 이걸
  놓치면 `out_dir` 이 `benchmark/corpusbench/data` 로 잡힙니다.
- 모듈 간 import 를 `from corpusbench.X import` 절대 경로로 바꿨습니다.
- `build_all.py` 의 runpy 스테이지 이름에 패키지를 붙였습니다.

`run_uc_baseline.sh` 는 지웠습니다 — 명령 세 줄짜리라 README 예시로 충분합니다.

검증: 15개 모듈 전부 import 성공, 14개 서브커맨드 `-h` 전부 동작, 경로 해석이
이전과 동일(`out_dir=benchmark/data`), 실제 채점과 compare 실행 확인. 진행 중이던
dapt-probe 를 중단했다가 새 구조로 재시작해 `resuming, 70 of 400` 으로 이어받는
것까지 확인했습니다.

### README 영문화

`benchmark/README.md` 의 제목과 표·본문이 한국어라 공개 저장소의 첫인상이 맞지
않았습니다. 전체를 영문으로 다시 썼습니다. 조문 예시(`연면적은 몇 ㎡ 이상…`),
자격 조사(이상/이하/미만), 기권 응답(`자료 없음`) 처럼 데이터 자체인 한국어는
그대로 뒀습니다 — 번역하면 무엇을 채점하는지가 흐려집니다.

같이 고친 것: 명령 예시를 전부 `cb.py` 형태로 바꾸고, 저장소에 없는 파일
(`../BENCHMARK_SPEC.md`, `run_corpus.py`) 참조를 걷어냈으며, 증설 후 갱신되지 않았던
문항 수를 실제 값으로 맞췄습니다(uc1 112 → 157, uc5 46 → 118).

### 코드 공개

`github.com/mac999/corpusbench` 로 공개했습니다. 도구 이름과 데이터셋 이름을
분리했습니다 — 파이프라인 자체(문서에서 사실 채굴 → 홀드아웃·probe 생성 →
closed/open 채점 → 유의성 검정)는 도메인과 무관하므로 `corpusbench`, 한국 건설
표준으로 만든 레퍼런스 데이터셋은 기존대로 `kcbench` 입니다. 코드의
`BENCHMARK_NAME` 은 후자를 가리키므로 건드리지 않았습니다. 빌드된 문항에
`kcbench-item-v2` 가 박혀 있어서, 바꾸려면 재빌드가 필요합니다.

공개 범위는 코드와 평가셋입니다. track 1 청크(13MB)와 학습 split(84MB)은 원문에서
가깝게 파생돼 재배포가 라이선스 문제라 제외했고, 빌드 스크립트로 재생성합니다.
`data/runs/` 도 뺐습니다 — 채점 결과물이지 벤치마크가 아니고, smoke 실행이 섞여
있었습니다. 기준선 수치는 README 표와 이 파일에 남습니다.

### 중단된 실행의 재개

평가가 죽으면 처음부터 다시 돌려야 했습니다. evaluate.py 가 트랙이 끝날 때만
파일을 쓰기 때문인데, probe 400문항이 두 번 연속 중간에 끊기면서 그때마다 몇
시간을 버렸습니다.

문항 단위 저널을 붙였습니다. 채점된 항목은 즉시 `data/runs/.ckpt/<tag>-<track>.jsonl`
에 flush + fsync 로 적히고, 다시 시작하면 이미 있는 항목을 건너뜁니다. 트랙이
점수를 쓰면 저널은 지워집니다. 세 가지를 지켰습니다:

- **빈 응답은 저널에 넣지 않습니다.** 서버가 죽은 동안 만들어진 기록이 살아남으면
  재시작해도 오답으로 굳습니다. dapt-probe 폐기가 정확히 그 사고였습니다.
- **설정이 바뀌면 저널을 버립니다.** 모델·언어·repeats·closed_book·문항수를 헤더에
  적어두고 하나라도 다르면 `.stale` 로 밀어냅니다.
- **깨진 마지막 줄은 무시합니다.** kill -9 가 남기는 흔적입니다.

빈 응답 가드도 추가했습니다(`max_consecutive_empty`, 기본 25). 기존
`max_consecutive_failures` 는 예외만 잡는데, 200 을 돌려주면서 본문이 비는 서버는
호출이 전부 "성공"하고 답이 전부 오답이 됩니다. 같은 사고의 두 번째 신호입니다.

재시도는 `run_resumable.sh` 가 맡습니다. 재시도했는데 새로 채점된 항목이 0개면
정체로 세고, 3회 정체하면 멈춥니다 — 고장난 실행이 점수로 남는 것보다 낫습니다.

검증: limit 12 로 돌리다 5문항에서 kill -9 → 저널 5건 보존, 점수 파일 미생성 →
재실행 시 "resuming, 5 of 400" 후 12문항 완주, 저널 삭제. repeats 를 바꿔 재실행하면
설정 불일치로 저널 폐기.

### repeats 3 → 1

`temperature` 가 0 인데 문항마다 3회씩 생성하고 있었습니다. 그리디 디코딩은
결정적이라 세 번 모두 같은 답이 나옵니다. base probe 실행(`v3-probe-closed.json`)
의 점수 560개를 전부 확인한 결과 **3회가 갈린 항목이 하나도 없습니다.** 3배
비용에 정보량은 0입니다.

`config.json` 의 `eval.repeats` 를 1로 낮췄습니다. 측정치: dapt-probe 가 문항당
36초에서 18초로 떨어졌고, probe + track 2 closed 합계가 약 8시간에서 2.7시간이
됐습니다. 점수는 같은 값이 나오므로 기존 기준선과 그대로 비교됩니다. 샘플링 분산을
보고 싶으면 temperature 와 repeats 를 함께 올려야 합니다.

### GPU 클럭 복구

8/17 강제종료 이후 부하 시 SM 클럭이 630MHz 에 고착하고 `SW Power Capping` 이
계속 잡혀 있었습니다. 드라이버 레벨 조작(-lgc/-rgc/--gpu-reset)도, 일반 재부팅도
듣지 않았고, 전원 케이블을 30초 이상 분리한 콜드 부팅에서 풀렸습니다. 대기전원이
남아 있으면 EC/SOC 전력예산 상태가 리셋되지 않습니다.

| 항목 | 고착 시 | 복구 후 |
|---|---:|---:|
| SM 클럭 (부하) | 624~630 MHz | 2190~2561 MHz |
| 전력 | 17.5 W | 92 W |
| bf16 8192³ matmul | 3.4 TFLOPS | 10.5 TFLOPS |
| ollama 생성 | — | 43.1 tok/s |

matmul 이 10.5 TFLOPS 에 머무는 것은 별개 문제입니다. GB10 은 compute capability
12.1 인데 설치된 torch 2.11.0+cu128 은 sm_80/90/100/120 커널만 담고 있습니다.
클럭당 효율이 고착 시와 같으므로(3.5배 클럭 → 3.1배 성능) 전력 문제가 아니라
원래부터 있던 한계입니다. ollama 는 llama.cpp 경로라 영향을 받지 않습니다.

### DAPT v1 퍼플렉시티

`qwen3-dapt:v1` (836 step LoRA, 병합 후 Q4_K_M) 의 track 1 퍼플렉시티는
7.589 → 4.553 으로 40.0% 내려갔습니다. 결과는 `data/runs/dapt-v1.json`,
부트스트랩 검정은 `data/runs/compare_v3-ppl-qwen3-8b_vs_dapt-v1.json`.
퍼플렉시티만으로는 습득인지 암기인지 갈리지 않으므로 probe·track 2 closed 평가가
남아 있습니다.

### dapt-probe 실행 결과 폐기

18:49 에 기록된 `data/runs/dapt-probe.json` (probe_score 0.013) 을 버렸습니다.
재부팅으로 ollama 가 내려가는 동안 evaluate.py 가 계속 돌면서 150~400번 문항이
전부 생성 실패로 채워졌습니다 — 로그에 `Connection refused` 가 250줄 남아 있고,
125/400 까지의 정상 구간과 나머지가 한 파일에 섞였습니다. 점수 0.013 은 모델
성능이 아니라 빈 응답의 비율입니다.

### 연속 생성 실패 시 트랙 중단

`evaluate.py` 는 트랙이 끝날 때만 파일을 쓰므로 중간 실패를 감지할 방법이
없었습니다. 서버가 사라지면 남은 문항이 전부 빈 응답으로 채점되고, 트랙은
정상 종료하면서 "빈 응답 비율"을 점수로 기록합니다.

`run_qa` 에 연속 실패 카운터를 넣고 `eval.max_consecutive_failures` (기본 20) 를
넘으면 RuntimeError 로 중단시킵니다. 연속 횟수를 기준으로 잡은 이유는, 간헐적
타임아웃은 성공 한 번에 카운터가 초기화되지만 죽은 서버는 초기화되지 않기
때문입니다. 20회는 repeats=3 기준 약 7문항 분량입니다.

ollama 를 내린 채로 확인: `--tracks probe --limit 30` 이 7/30 문항에서 중단되고
결과 파일을 남기지 않습니다.

### GB10 클럭 저하 (미해결)

8/17 강제종료 이후 GPU 가 부하 시 630MHz / 17.5W 에 고착돼 있습니다. 정상
재부팅으로 복구된다고 봤으나 8/18 재부팅 후에도 동일합니다.

| 항목 | 값 |
|---|---|
| SM 클럭 (부하) | 624~630 MHz (최대 3003 MHz) |
| 전력 | 17.5 W |
| bf16 8192³ matmul | 3.4 TFLOPS |
| Clocks Event Reason | SW Power Capping |

probe 평가가 125문항에 2시간 50분 걸린 것이 이 상태의 실측치입니다. 정상
클럭에서의 예상은 400문항 1시간 이내였습니다.

## v3.1 — 2026-08-16

### uc3 `unknown` 라벨 제외

정답이 `unknown`인 문항은 모델의 정직한 판정을 오답으로, 주석자의 판단 보류를
정답으로 칩니다. qwen3-vl:30b 기준선에서 `unknown` 9문항이 전부 오답 처리된
것이 확인되어 config `exclude_labels`(기본 `["unknown"]`)로 정답 키와 보기
양쪽에서 제외했습니다. 48 → 39문항(비교 17 / 단계 22), 같은 모델 재측정:

| | v3 (48문항) | v3.1 (39문항) |
|---|---:|---:|
| uc3 전체 | 0.375 | **0.590** |
| bim_site_comparison | 0.333 | 0.706 |
| progress_assessment | 0.417 | 0.500 |

0.215 차이 전체가 채점 인공물이었습니다. 실행 기록 `v3.1-uc-qwen3vl-30b--uc3`.

### uc1 nameset·uc5 증설

80% 판정의 검출력이 부족한 두 트랙을 늘렸습니다(계산은 STANDARDS_REVIEW.md).

- **uc1 nameset 28 → 72.** 병목은 두 가지였습니다: 문서당 목록 1개 제한
  (`nameset_max_per_doc` 설정으로 승격, 3으로), 이름 패턴 필터(카테고리 전체
  269문서로 확대). 85개를 목표로 했으나 채굴기 규칙을 통과하는 목록이 72개가
  전부 — 남은 한계는 코퍼스입니다. CI 반폭 ±18%p → ±11%p.
- **uc5 46 → 118.** `min_items_per_list` 4 → 3(3항 목록에서 1개 제거도 유효한
  문항), 패턴 필터 제거. CI 반폭 ±12%p → ±7%p.
- uc1 합계 157문항(홀드아웃 100), uc5 118문항(홀드아웃 22). 문항 집합이
  바뀌었으므로 기준선을 재측정했습니다(`v3.1-uc-qwen3-8b--{open,closed}`):

| 트랙 | 유형 | 문항 | open | closed |
|---|---|---:|---:|---:|
| uc1_safety | numeric | 85 | 0.953 | 0.176* |
| uc1_safety | nameset | 72 | 0.531 | 0.000* |
| uc5_incident | nameset | 118 | 0.660 | 0.022 |

\* closed 합산 0.082. uc5는 신규 문항이 더 어려워 open이 0.778 → 0.660으로
내려갔고, 손실의 주범은 precision(0.61) — 요구된 누락 조치 외의 항목까지
나열하는 경향입니다(recall 0.82). uc1 nameset은 0.415 → 0.531로 추정이
안정화됐습니다. 목록형 응답이 80% 목표 대비 실질 격차라는 진단은 유지되며,
이제 ±7~11%p 검출력으로 말할 수 있습니다.

### 프롬프트 언어 비율

에이전트 운용 언어가 한국어이므로 `eval.lang_mix`(기본 ko 0.8 / en 0.2, 4:1)와
`evaluate.py --lang mix` 를 추가했습니다. 문항 id 해시로 언어를 정하므로 같은
문항은 매 런 같은 언어로 물어, 전후 비교에 언어 변화가 섞이지 않습니다. 집계에
`by_lang` 분리가 붙습니다. 모든 문항이 ko/en 쌍을 이미 갖고 있어 데이터 재생성은
없습니다. 기존 기준선은 `--lang ko` 로 측정되었고 그 비교 체계는 그대로입니다.

## v3 — 2026-08-16

### 유스케이스 트랙 추가

에이전트의 다섯 유스케이스(안전 확인, 철근 검사, 현장↔BIM 비교, 규정 위반 조사,
사고 분석)를 벤치마크가 직접 재도록 `build_usecases.py` 와 config의 `usecases`
레지스트리를 추가했습니다. UC 하나 = config 엔트리 + (필요 시) builder 함수
하나. evaluate.py 는 레지스트리를 읽어 `--tracks uc` 로 채점하므로 코드 수정
없이 UC가 늘어납니다. 목표 지표는 RAG 장착 시 출력 정확도 80% 이상 — 검색이
조문을 건네주는 open book이 운용 측정입니다.

- **uc1_safety 112문항 / uc2_rebar_spec 150문항** — track 2 채굴기를 문서
  필터로 재사용. 최초 필터(작업지침류 이름 패턴)는 6·7문항밖에 내지 못해
  카테고리 전체로 넓혔습니다(03 안전 211문서, 01+02 기준·시방 52문서).
  안전 작업지침·시방서 대부분이 학습 측이므로 해당 문항은 probe와 같은
  `contamination: "intentional"` 표시를 갖고, 집계에 `by_split` 이 분리됩니다.
- **uc3_bim_site 48문항** — 홀드아웃 6개 IFC 모델의 `bim_site_comparison`(BIM
  렌더+현장사진 교차 판정)과 `progress_assessment`(기성 단계) 라벨 사용.
  라벨은 생성 시 주석이라 IFC 카탈로그보다 약한 근거이며 문항이 그렇게
  명시합니다. 비교 라벨은 mismatch로 치우쳐(15/24) 항상 mismatch만 답해도
  62%가 나오므로 `by_task` 분리 없이 읽으면 안 됩니다.
- **uc4_faithfulness 160문항 (교체 80 / 대조 80)** — 기존 closed book 채점에서
  6개 모델 전부 무응답률 0.0%로, 모르면 지어내는 것이 지배적 실패 모드였습니다.
  track 2 numeric 문항의 조문을 무관한 조문으로 바꾸고(정답 문자열이 교체
  조문에 없음을 검증, 잔존 0건) `자료 없음` 기권만 정답으로 칩니다. 대조
  문항이 절반이라 전부 기권하는 모델은 50%에 멈춥니다.
- **uc5_incident 46문항** — 실제 사고 사례 데이터가 코퍼스에 없어, 작업지침
  각 호 목록에서 일부 조치를 제외하고 "확인된 조치" 시나리오를 만든 뒤 누락
  조치를 묻습니다. 정답은 제외한 부분집합 그대로라 기계 검증이 됩니다.
- **퍼지 nameset 채점.** uc5 스모크에서 모델이 의미상 정답(`방수구역마다
  일제개방밸브 설치`)을 내고도 문자열 집합 비교로 0점이 됐습니다. 산문형
  답에는 `match_mode: "fuzzy"`(내용어 60% 커버리지, 1:1 그리디 매칭)를
  적용합니다. 같은 문항이 정확 일치 0.000 → 퍼지 0.667로, 80% 달성 가능
  기준이라는 요구와 정합합니다. track 2·3 채점은 그대로입니다.

### 기준선 (v3-uc-*, 2026-08-16)

`qwen3:8b`(텍스트), `qwen3-vl:30b`(uc3), repeats 1. 실행 기록은
`data/runs/v3-uc-qwen3-8b--{open,closed}.json`, `v3-uc-qwen3vl-30b--uc3.json`.

| 트랙 | 유형 | 문항 | open | closed |
|---|---|---:|---:|---:|
| uc1_safety | numeric | 84 | 0.964 | 0.167 |
| uc1_safety | nameset | 28 | 0.415 | 0.000 |
| uc2_rebar_spec | numeric | 150 | 0.947 | 0.093 |
| uc4_faithfulness | 교체 80 | | 기권 0.950 | — |
| uc4_faithfulness | 대조 80 | | 정답 0.838 | — |
| uc5_incident | nameset | 46 | 0.778 | 0.025 |
| uc3_bim_site | label | 48 | 0.375 | — |

읽는 법.

- **80% 목표 대비 격차는 uc1 nameset(0.415) 하나입니다.** 수치형은 open book
  0.95 안팎으로 이미 목표 위이고, closed 수치(0.09~0.17)는 파인튜닝이 올려야
  할 값입니다. track 2와 같은 패턴이므로 목록형 응답 개선이 SFT의 최우선
  과제입니다.
- **uc4: 기권 선택지를 명시하면 지어내기가 거의 사라집니다.** v2 closed book
  채점에서 무응답률 0.0%였던 같은 모델이, `자료 없음`을 지시문에 넣자 엉뚱한
  조문에서 95% 기권했습니다. 대조 문항 손실(0.838)의 대부분은 과잉 기권(10%)
  입니다. RAG 에이전트 프롬프트에 기권 지시를 넣는 것이 사실상 무료 안전
  장치라는 뜻입니다.
- **uc3은 라벨 신뢰도 문제가 실측으로 확인됐습니다.** 비교 과제에서 항상
  mismatch만 답하는 전략이 0.625인데 qwen3-vl:30b가 0.333입니다. 모델이
  라벨보다 나쁘다기보다 라벨 자체(생성 시 주석, `unknown` 7건 전부 오답 처리)
  가 채점 기준으로 약하다는 신호입니다. 사람 검수 전까지 uc3 점수는 방향
  지표로만 읽어야 합니다.

## v2 — 2026-08-15

### 하네스 결함 수정

세 가지가 채점 자체를 막고 있었습니다.

- **`num_ctx` 미지정.** 서버가 모델 최대 컨텍스트로 KV 캐시를 잡아 qwen3 기준
  131k×8 = CPU에 40GB를 할당했고, 이 로드를 세 번 연달아 시도하다 장비가 멈췄습니다
  (`ollama_np8.log`, 16:23·16:27·16:30 각 7분39초·3분36초·2분48초 후 500).
  `eval.num_ctx: 8192` 로 고정.
- **`think: false`.** 사고형 모델에서 이 옵션은 사고를 끄지 않고 **분리만 해제**합니다.
  CoT가 `response` 에 섞여 들어가 예산 안에 정답이 나오지 않았습니다. 실측:
  `num_predict=1024` → `done_reason=length`, thinking 2,732자, response 0자.
  옵션 제거 후 동일 문항에서 6문항 스모크 0.0 → 0.833.
- **`num_predict` 부족.** 1024에서 numeric 12%, nameset 75%가 빈 응답이었습니다.
  4096으로 올리고 유형별 `no_answer` 를 실행 기록에 남깁니다 — 빈 응답이 오답으로
  섞이면 파인튜닝 전후 비교에서 하네스 결함이 성능 변화로 읽힙니다.

### 문항 생성 규칙

v1은 400문항 중 절반이 사람도 답할 수 없었습니다.

- **numeric.** 주어를 숫자 앞에서 역방향으로 자르되, 앞 절의 꼬리가 붙은 경우
  (`있는 유량측정장치를 펌프 정격토출량`), 괄호 불균형, 다른 계측값 포함, 절 경계
  침범, 부사형 종결, 동사구 이월(`졸업한 후는`), 표 파편(`4우수 5내구성 경과년수`),
  토큰 중간 시작(`·정격하중`)을 각각 거부합니다. 194 → 132문항.
- **동일 단위·한정어 처리.** v1은 주어 문자열이 다르기만 하면 통과시켜
  `펌프 정격토출량 150%` 와 `…를 펌프 정격토출량 175%` 를 함께 냈고, 모델이 175를
  답해 오답 처리됐습니다. 주어 품질 검사를 먼저 통과시킨 뒤 **주어가 서로 포함관계인
  경우만** 거부하도록 순서를 바꿔, 고압식/저압식처럼 구분 가능한 쌍은 살립니다.
- **nameset.** 질문 머리말을 청크 첫 줄 60자에서 뽑던 방식을 버리고, 목록을 예고하는
  도입 문장(`다음 각 호`, `다음과 같다`)을 요구합니다. 도입 문장이 없으면 조문 제목
  (`제9조(전원 등)`)을 식별자로 씁니다. 청크 끝까지 이어지는 목록(잘림), `<삭제>`
  항목, 1부터 시작하지 않는 번호 열은 거부. 206 → 42문항이지만 F1 0.021 → 0.608.
- **채점 정규화.** NFKC + 공백·문장부호 정규화 후 집합 비교. 원문 그대로를 요구하면
  지식이 아니라 전사 능력을 재게 됩니다.

### 홀드아웃

- **IFC 파서 회귀 픽스처 제외.** 코퍼스 93개 모델 중 57개가
  `06_reference_and_test`(`wrong-geometry`, `segfault`, `infiniteLoop`)라 비례 추출이
  track 3를 이것들로 채웠습니다(23문항 중 17개). 같은 채점을 출처별로 나누면
  픽스처 nameset F1 0.243 vs 실제 건물 0.719. 카테고리 제외 + 요소 종류 2개 이상 요구.
- **IFC 비율 0.25 → 0.5.** 제외 후 적격 모델이 12개뿐이라 25%면 3개입니다. VLM 학습
  행의 89%(1,740/1,965)가 픽스처에서 나오므로 실제 모델을 평가로 더 돌려도 학습
  손실이 작습니다.

### 오염 검증

- **텍스트 다이제스트 기준 제외 추가.** 문서명으로만 제외했을 때 홀드아웃 문항
  **765건의 본문이 학습셋에 남아 있었습니다**. 코퍼스가 같은 규정을 중복 수집하기
  때문입니다 — `…_20240724` 와 `…_20240724__1`, 원문과 개정안 쌍, 조문을 공유하는
  형제 기준(REMAN 301/303). `make_train_split.py` 가 청크 해시로도 거르고, 그렇게
  제거된 행 수와 해당 문서를 매니페스트에 따로 기록합니다.
- **문항별 출처 기록.** 생성 파일 경로, 행 번호, 행 안의 문자 구간, 청크 sha256.
  `verify_provenance.py` 가 `source_exists / source_matches / in_holdout /
  absent_from_train` 4개를 재검사해 `provenance.jsonl` 과
  `contamination_report.json` 을 씁니다.

### 규모

문항 수와 홀드아웃 비율을 실측 비교한 결과입니다.

| 설정 | 문항 | numeric | 홀드아웃 | McNemar 검출 한계 |
|---|---:|---:|---:|---:|
| 0.10 + 문서당 4 | 174 | 132 | 10.1% | 6.6%p |
| 0.15 + 문서당 12 | 294 | 236 | 13.3% | 4.9%p |
| **0.20 + 문서당 12** | **395** | **320** | **16.3%** | **4.2%p** |
| 0.25 + 문서당 4 | 387 | 297 | 18.5% | 4.4%p |

문서당 한도를 올리는 쪽이 홀드아웃을 키우는 것보다 효율적입니다. 0.20+12를 채택해
학습셋은 DAPT 26,767행 / SFT 15,666행이 남습니다.

### open book / closed book 분리

가장 큰 설계 변경입니다. v1·v2 초기까지 track 2는 조문을 프롬프트에 넣어 물었는데,
그건 독해력 측정이지 지식 측정이 아닙니다. 동일 60문항에서 지문만 제거한 결과:

| | 정확도 |
|---|---:|
| open book | 0.933 |
| closed book | 0.167 |

46문항이 지문 있을 때만 맞았고 그 반대는 0건. 6개 모델 사다리로 확인하니 open book은
3B 0.849 / 30B 0.932로 모델을 구분하지 못하고, closed book은 크기·계열과 무관하게
0.099~0.151에 몰립니다. `--closed-book` 추가, `run_matrix.py` 가 gap을 별도 표로 냅니다.

### 유의성 검정

`compare.py` 가 델타 부호만 보고 개선 표시를 붙이고 있었습니다. 동일 문항 대응 비교로
교체 — numeric은 McNemar 정확검정(판정이 바뀐 문항만 계산), 연속 지표는 paired
bootstrap 95% 신뢰구간(시드 고정). 0을 포함하면 노이즈로 표기합니다.

### 트랙 1

ollama 0.32.1은 프롬프트 토큰 logprob을 반환하지 않습니다(`options.logprobs` 무시,
최상위 `logprobs: true` 는 생성 토큰만, `/v1/completions` 의 `echo` 무시). 게다가
`num_predict: 0` 은 응답 없이 무한 대기합니다 — 180초 타임아웃까지 반환 없음.
`perplexity.py` 를 만들어 transformers로 직접 계산합니다. Qwen3-8B 기준선 **7.589**
(5,381청크, 249만 토큰, 182분).

### 검수

자동화할 수 없는 판정과, 자동화할 수 있는 대상 선별을 분리했습니다. `triage_items.py`
가 여러 모델 채점을 교차해 `consensus_wrong` / `disagreement` / `no_answer` 를 뽑고
오류율 추정용 무작위 표본을 더합니다(실측 전체의 8.6%). `apply_review.py` 가 판정을
`reviews.json` 에 누적하고 `build_tracks.py` 가 반려 문항을 제외합니다. 문항 id가
내용 해시라 재빌드 후에도 문구가 같으면 판정이 유지됩니다.

### 패키징

`export_dataset.py` 가 `manifest.json`(파일별 sha256·행수, 트랙/카테고리별 문항 수,
빌드 config, 오염 요약), `DATASET_CARD.md`, lm-evaluation-harness 태스크를 씁니다.

### 정리

로그와 CLI를 영문 ASCII로 통일하고 장식 문자를 제거했습니다. 주석을 줄여 3,626 →
3,345줄.

### probe 세트

track 2가 무엇을 재고 있는지 확인하다 나온 문제입니다. 홀드아웃 문항 320개 중 주어와
정답이 **같은 학습 행에 함께 등장하는 것은 79개(25%)** 뿐입니다. 나머지 241개는
학습 데이터 어디에도 답이 없어서 파인튜닝으로 배울 수가 없습니다. 홀드아웃이 그
문서들을 뺐으니 당연한 결과지만, 이는 track 2가 **습득이 아니라 일반화**를 재고
있다는 뜻입니다.

`build_probe.py` 로 학습 측 문서에서 같은 miner를 돌려 400문항(numeric 320 /
nameset 80)을 만들었습니다. 검증 결과 **83%**가 학습 데이터에 답이 있습니다
(track 2는 25%). 두 세트가 다른 질문에 답합니다:

| 세트 | 출처 | 학습에 답 존재 | 답하는 질문 |
|---|---|---:|---|
| track 2 | 홀드아웃 문서 | 25% | 못 본 규정에 일반화하는가 |
| probe | 학습 문서 | 83% | 가르친 것을 습득했는가 |

오염이 의도적이므로 모든 행이 `split: "train"`, `contamination: "intentional"` 을
가집니다. probe 점수를 벤치마크 결과로 보고하면 안 됩니다.

이 발견 때문에 앞서 제시한 성공 기준(closed numeric 0.166 → 0.40)은 과도했습니다.
track 2의 현실적 상한은 학습 가능한 25%를 완전히 익히는 수준, 즉 0.25~0.30입니다.

### config 확장

개발자가 모델 규모나 장비를 바꿀 때 손대야 할 값들이 코드에 박혀 있었습니다.
`probe`, `perplexity`(max_length·dtype·device·log_every), `compare`(alpha·bootstrap
rounds·seed), `triage`(min_models·sample·seed·no_answer_threshold) 섹션을 추가하고,
`eval` 에 `temperature`·`models`·`book` 을 노출했습니다. CLI 플래그가 여전히
설정을 덮어씁니다.

### 기준선

`qwen3:8b`, 파인튜닝 전:

| 지표 | 문항 | 값 |
|---|---:|---:|
| track 1 퍼플렉시티 | 5,381청크 | 7.589 |
| track 2 numeric (closed) | 320 | 0.166 |
| track 2 nameset F1 (closed) | 75 | 0.000 |
| track 2 numeric (open) | 320 | 0.953 |
| track 2 nameset F1 (open) | 75 | 0.582 |
| probe numeric (closed) | 320 | 0.169 |
| probe nameset F1 (closed) | 80 | 0.000 |

probe와 track 2의 base 점수가 사실상 같습니다(0.169 vs 0.166). 학습 전에는 두
세트가 구분되지 않는 것이 정상입니다 — 아직 아무것도 학습하지 않았으므로 학습
문서든 홀드아웃 문서든 모델에게는 똑같이 낯섭니다. 차이는 학습 후에 벌어져야 하고,
그 패턴이 진단이 됩니다.

| 학습 후 | 해석 |
|---|---|
| probe 상승, track 2 상승 | 습득과 일반화 모두 성공 |
| probe 상승, track 2 정체 | 코퍼스는 외웠으나 일반화 실패 |
| 둘 다 정체 | 학습 자체가 실패 |

## v3.9.1 — 2026-10-02

### 정정: uc6 open-closed 짝 통계

v3.9의 −0.0148 / McNemar p=0.560은 구 그레이더 open run과의 짝이었다.
재채점 open(0.4136)과 같은 그레이더의 closed(0.3951)로 다시 짝지으면
**−0.0185, chi2=0.565, p=0.452** (open만 정답 181 / closed만 166). 결론은
동일하다 — 차이는 여전히 우연 수준이고 두 조건 모두 기준선 0.500 아래다.
공개 문서는 이 짝으로 통일했다.


### ECE에 소집단 분해가 없었다 (수정, 26d3253)

트랙별로는 나뉘어 있었지만 트랙 안에서는 범주·개정노출도·split·답유형을
통으로 계산했다. 같은 확신 구간 안에서 과신 집단과 과소신 집단이 섞이면
구간 평균이 상쇄돼, 둘 다 엉망인데 통합 ECE가 보정된 것으로 읽힌다(합성
재현: 통합 0.150 vs volatile 소집단 0.450). `by_volatility / by_split /
by_eval_type / by_category` 신뢰도 표를 추가했고 30점 미만 집단은 채점하지
않는다고 명기한다. 각 점이 volatility·split을 기록하므로 새 run은 결합 없이
분해된다. self-consistency 확신은 k표본이면 k+1개 값뿐인 이산값이라
`confidence_levels`로 실제 지지집합 크기를 함께 기록한다.

구판 base-ece-nt(sft 320, closed)를 id 결합으로 사후 분해한 결과는 상쇄가
아니라 전 소집단 균일 과신이었다: volatile ECE 0.616(확신 0.75/정확도 0.14),
unknown 0.666(0.80/0.13). 확신을 에스컬레이션 신호로 쓰기엔 위험한 수준.

### 나머지 채점기 감사 — 재채점 필요 결함 없음

전부 실데이터 대조로 확인했고, 결함이 없다는 결론도 측정이므로 기록한다.

- **uc4 기권 탐지(ABSTAIN_RE)**: 바꿔치기 문항 실응답 160건(open 80 + closed
  80)에서 다른 표현("판단할 수 없" 등)으로 기권했는데 놓친 사례 **0건**.
  open에서 76/80 포착, closed의 5/80은 모델이 실제로 기권하지 않은 것.
- **nameset `_lines` 머리말 오염 가설**: nameset 실응답 264건에서 머리말 줄
  포함 응답 **0건** — think-off 모델은 항목만 낸다. 비문제.
- **mapping**: vlm 실응답에 JSON 따옴표 키 형태 0건, 0.00 1건은 빈 응답
  (no_answer). 비문제.
- **selfcheck**: 분리도·플래그 정밀도 검증이 내장돼 있고 채점 결함 없음.
  소집단 분해만 없는데 탐지기 검증용이라 우선순위 낮음 — todo.
- **compare**: 통계 모듈(부트스트랩·알파)은 이번 감사 범위 밖. todo에 명기.

### uc7 수리의 측정 (uc7v1-regrade / uc7v2-open, 2026-10-02)

같은 조건(figure 분리 그레이더, llama70b 주도 3인 패널, qwen3:8b)으로 v1과
v2를 모두 채점했다.

| | v1 (128) | v2 (116) |
|---|---:|---:|
| grounded | 0.6562 | 0.6810 |
| 판정 일치도 | 0.876 | 0.871 |

주변부 +0.025는 전부 구성 효과다. 두 트랙이 공유하는 임계값 114쌍으로
짝지으면 grounded **0.6842 = 0.6842** (각 방향 2건, McNemar p=0.62). 강화된
심사가 제거한 14문항의 v1 점수는 0.4286으로, 유지 문항 0.6842와 뚜렷이
갈린다 — 수리는 점수를 다시 매긴 것이 아니라 **정답이 여럿인 키로 모델에게
벌점을 주던 문항을 제거**했다. 짝지은 차이 0이 과대포장이 없다는 검증이다.

공개된 0.711은 어느 열과도 비교 불가다: figure 접힌 grounded + 소형 3인
패널 조건이었다. 같은 문항을 70b 주도 패널로 다시 재면 0.6562 — 큰 판정자가
더 자주 반대하고(일치도 0.918→0.876) 그것이 느슨해진 결합 정의를 상회한다.
두 조건의 경계는 그레이더만큼이나 패널이다.

재실행 내구성: 판정 호출 500이 35회 발생했지만 재시도가 전부 흡수해
**표 손실 0건**(250문항 전부 3인 패널). keep_alive 수정 전에는 같은 오류로
run이 두 번 죽었다.

## v4.2 — 2026-10-24

v053cap (refusal rows capped at 5%, 10,925 rows, seed 20260814) scored on the
v053 key. The cap did not repair the full-arm regression: open-book uc4 0.675
(v053 0.725, v052 0.956), uc5 0.314, uc6_v2 0.297 with 40% abstention (v053:
60%, v052: 2%). Counter-evidence against the refusal-share hypothesis: n2202
carries the same 17.8% refusal share as the full set and scores normally
(uc6_v2 0.754, 8% abstention). The remaining driver is training exposure —
682 steps for the large arms vs 138 for n2202 — over-fitting the cautious
reply style. Next candidate: v053 full at 1 epoch instead of the v053cap seed
repeats. Evidence: ground_truth_v053/runs/v053cmp-v053cap-{open,closed}.json.

## v4.3 — 2026-10-26

Seed repeats (7, 42) of v052 and n2202 scored. v052 is stable across seeds
(open uc6_v2 0.769 ± 0.028, abstention 2-6%). n2202 is not: uc6_v2 abstention
8% / 18% / 84% by seed, score 0.754 / 0.673 / 0.185. Revised diagnosis: the
17.8% refusal rows make abstention collapse a stochastic failure mode — data
order alone can tip it at 2,202 rows, and more exposure raises the odds (the
full-set arms always tip). v052's 0.7% refusal share carries no such risk.
Pipeline switched to run_experiment.sh (exp_v053cmp.json); v053cap-s2/-s3
dropped, v053e1 (full data, 1 epoch) training to isolate the exposure axis.
Evidence: ground_truth_v053/runs/v053cmp-{v052,n2202}{,-s2,-s3}-open.json.

## v4.4 — 2026-10-27

v053e1 (full set, 1 epoch, 397 steps) scored: partial repair only — open uc4
0.825 (v053 0.725, p=0.007), uc6_v2 0.364 with 43% abstention, still below
base (p~0). Exposure attenuates the abstention collapse, refusal share
creates it; neither remedy repairs it. Round 2 complete (ALL_DONE 07:52).
Worked example-4 written (doc/worked-example-4.md, README v4.2 revision row),
commits 6e179e9, cd2a8f6.

## v4.3 — 2026-11-08
Tooling only; no item or score changed. Expert-review loop moved into the tool:
webview review tab (triage queue walk, verdict saved into the queue with .bak,
context expansion from provenance, law.go.kr link, keyboard 1/2/3/0 and arrows),
`cb.py sheet` for the English-header xlsx round trip, review queues excluded
from the track listing, read-only demo shows controls disabled and bundles
review_queue_demo.jsonl (12 items), pytest suite for the webview endpoints
(benchmark/tests/, 24 tests). The 235-item model-draft sample exists locally as
ground_truth_v053/review_queue_sample235.jsonl (gitignored) and was handed to
the user for review on their laptop against the bundled v052 out_dir.

## v4.5 — 2026-11-16
No item or score changed. Expert review of the 235-item v053 sample finished:
187 confirmed (79.6%), 27 defective (11.5%, Wilson 95% 8.0–16.2%),
21 ambiguous (8.9%). By track, defective/ambiguous: track2 2/4, uc1 4/4,
uc2 2/5, uc4 1/1, uc5 10/0, uc6_v2 6/6, uc7_v2 2/1. The rater overrode 16
of 235 model drafts (agreement 93.2%, kappa 0.81). Ten uc6 verdicts on a
contradict key were entered with the buttons read as compliant/non-compliant
and were swapped back; each carries verdict_as_entered and verdict_remap.
Defect classes for v054: enumeration cut short or truncated (uc5), condition
or grading-band values mined as limits (uc1, uc2, uc6, track2), adjacent or
deleted clause cited (uc5, uc7), PDF artefacts (fused heading, formula symbols
lost as placeholder glyphs), and template questions with no document or clause
anchor, which closed-book items cannot resolve.
Evidence: ground_truth_v053/final_review/review_queue_sample235.expert_final.jsonl
(local, gitignored).
