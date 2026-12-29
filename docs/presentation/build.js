// Builds the presentation. Usage: node build.js <output.pptx>   (needs pptxgenjs and the theme helper given in APPLY_THEME)
const pptxgen = require("pptxgenjs"), fs = require("fs"), path = require("path");
const { applyTheme } = require(process.env.APPLY_THEME);
const OUT = process.argv[2], IMG = path.join(__dirname, "images"), UML = path.join(__dirname, "..", "uml");
const THEME = { name: "Standards Review", headFontFace: "맑은 고딕", bodyFontFace: "맑은 고딕",
  colors: { dk1: "1C2420", lt1: "FFFFFF", dk2: "16382A", lt2: "F1F5F2", accent1: "1F6B4A", accent2: "D98324", accent3: "6FA58A", accent4: "2F6DB5", accent5: "A9B5AE", accent6: "B5342C", hlink: "1F6B4A", folHlink: "566159" } };
const p = new pptxgen(), C = p.SchemeColor;
p.layout = "LAYOUT_WIDE"; p.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
p.title = "기준 검토 AI 에이전트 시스템 설명서"; p.author = ""; p.company = ""; p.subject = "";
const W = 13.33, M = 0.6;
const title = { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: W - 2 * M, h: 0.75, fontSize: 28, bold: true, color: C.text2, align: "left", valign: "middle", margin: 0 }, text: "" } };
const number = { x: W - 1.1, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: C.text1, align: "right" };
const foot = { text: { text: "기준 검토 AI 에이전트 시스템 설명서", options: { x: M, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.text1, margin: 0, isTextBox: true } } };
p.defineSlideMaster({ title: "표지", background: { color: C.text2 }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.3, w: 11, h: 1.1, fontSize: 40, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 3.6, w: 11, h: 1.4, fontSize: 18, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } }] });
p.defineSlideMaster({ title: "장 구분", background: { color: C.text2 }, slideNumber: { ...number, color: C.background2 }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.7, w: 11, h: 0.9, fontSize: 36, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 3.8, w: 11, h: 1.6, fontSize: 18, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } }] });
p.defineSlideMaster({ title: "본문", background: { color: C.background1 }, slideNumber: number, objects: [title, foot] });

let section = "";
const start = (name, no, body) => { section = name; p.addSection({ title: name }); if (no) { const s = p.addSlide({ masterName: "장 구분", sectionTitle: name }); s.addText(`${no}. ${name}`, { placeholder: "title" }); s.addText(body, { placeholder: "body" }); } };
const slide = t => { const s = p.addSlide({ masterName: "본문", sectionTitle: section }); s.addText(t, { placeholder: "title" }); return s; };
const text = (s, v, x, y, w, h, o = {}) => s.addText(v, { x, y, w, h, fontSize: 14, color: C.text1, align: "left", valign: "top", margin: 0, isTextBox: true, ...o });
const bullets = (s, items, x, y, w, h, o = {}) => text(s, items.map((t, i) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: i < items.length - 1, paraSpaceAfter: 7 } })), x, y, w, h, o);
function table(s, head, rows, colW, y = 1.4, o = {}) {
  const th = head.map(t => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.accent1 }, valign: "middle" } }));
  s.addTable([th, ...rows.map((r, i) => r.map((t, j) => ({ text: String(t), options: { bold: j === 0, fill: { color: i % 2 ? C.background2 : C.background1 }, valign: "middle" } })))],
    { x: M, y, w: colW.reduce((a, b) => a + b), colW, fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: C.accent5 }, margin: [0.05, 0.1, 0.05, 0.1], ...o });
}
/* A screen on the left with numbered marks, the same numbers explained on the right. */
function screen(t, file, marks, alt) {
  const s = slide(t), w = 8.55, h = w * 9 / 16, y = 1.45;
  s.addImage({ path: path.join(IMG, file), x: M, y, w, h, altText: alt, objectName: "화면 캡처" });
  s.addShape(p.ShapeType.rect, { x: M, y, w, h, fill: { type: "none" }, line: { color: C.accent5, width: 0.75 }, objectName: "화면 테두리" });
  const x = M + w + 0.35, step = Math.min(1.02, 5.3 / marks.length);
  marks.forEach(([mx, my, head, body], i) => {
    const dot = (cx, cy, k) => s.addText(String(i + 1), { shape: p.ShapeType.ellipse, x: cx, y: cy, w: 0.27, h: 0.27, fill: { color: C.accent2 }, color: C.background1, bold: true, fontSize: 11, align: "center", valign: "middle", margin: 0, objectName: `${k} ${i + 1}` });
    dot(M + w * mx - 0.135, y + h * my - 0.135, "번호"); dot(x, y + i * step, "설명 번호");
    text(s, [{ text: head, options: { bold: true, breakLine: true } }, { text: body, options: { fontSize: 12 } }], x + 0.38, y + i * step, W - M - x - 0.38, step - 0.05, { objectName: `설명 ${i + 1}` });
  });
  return s;
}
function png(f) { const b = fs.readFileSync(f); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }
/* A diagram, scaled into its area, with notes beside it. */
function uml(t, file, notes, side = 3.4) {
  const s = slide(t), f = path.join(UML, file + ".png"), [iw, ih] = png(f), aw = W - 2 * M - (notes ? side + 0.35 : 0), ah = 5.5, k = Math.min(aw / iw, ah / ih);
  s.addImage({ path: f, x: M + (aw - iw * k) / 2, y: 1.4 + (ah - ih * k) / 2, w: iw * k, h: ih * k, altText: t, objectName: "UML" });
  if (notes) { const x = W - M - side; s.addShape(p.ShapeType.rect, { x, y: 1.4, w: side, h: 5.4, fill: { color: C.background2 }, line: { type: "none" }, objectName: "설명 영역" }); bullets(s, notes, x + 0.2, 1.6, side - 0.4, 5.0, { fontSize: 13 }); }
  return s;
}

// ------------------------------------------------------------------ cover
start("표지"); let s = p.addSlide({ masterName: "표지", sectionTitle: "표지" });
s.addText("기준 검토 AI 에이전트 시스템", { placeholder: "title" });
s.addText([{ text: "개요, 기능, 화면, 아키텍처 설명서", options: { breakLine: true } }, { text: "적용 분야: 도로 설계·시공 기준 검토", options: { breakLine: true } }, { text: "2026-12-28", options: {} }], { placeholder: "body" });
s = slide("목차");
[["1", "개요", "목적, 적용 범위, 데이터 현황, 사용자와 유스케이스"], ["2", "기능", "기능 목록, 질의 처리 절차"], ["3", "화면", "검토, 검색, 데이터, 그래프, 성능 비교, 측정 로그"],
 ["4", "아키텍처", "구성, 패키지, 클래스, 시퀀스, 배포, 설정"], ["5", "평가 및 운영", "성능 평가, 시험 결과, 제한사항, 운영 및 확장 절차"]].forEach(([n, a, b], i) => {
  const y = 1.55 + i * 1.02;
  s.addText(n, { shape: p.ShapeType.ellipse, x: M, y, w: 0.6, h: 0.6, fill: { color: C.accent1 }, color: C.background1, bold: true, fontSize: 18, align: "center", valign: "middle", margin: 0, objectName: `장 ${n}` });
  text(s, a, M + 0.9, y, 3, 0.6, { fontSize: 20, bold: true, valign: "middle" }); text(s, b, M + 3.9, y, 8, 0.6, { fontSize: 15, valign: "middle" });
});

// --------------------------------------------------------------- overview
start("개요", 1, "시스템의 목적과 적용 범위, 구축된 데이터, 사용자별 유스케이스");
s = slide("시스템 목적 및 적용 범위");
[["목적", ["설계값과 시공값을 입력받아 적용 조문을 검색한다.", "기준값과 비교하여 적합 여부를 판정한다.", "판정 근거 조문과 부족한 조건을 함께 표시한다."]],
 ["적용 범위", ["도로의 구조·시설 기준에 관한 규칙", "KDS/KCS 도로, 교량, 터널, 지반 분야", "텍스트, 사진, 스캔 문서, PDF 입력"]],
 ["제외 범위", ["BIM 모델 및 도면 파일의 자동 해석", "구조 계산", "법적 효력이 있는 최종 판정"]]].forEach(([h, items], i) => {
  const w = 3.85, x = M + i * (w + 0.29);
  s.addShape(p.ShapeType.rect, { x, y: 1.5, w, h: 3.6, fill: { color: C.background2 }, line: { type: "none" }, objectName: h });
  text(s, h, x + 0.25, 1.7, w - 0.5, 0.45, { fontSize: 18, bold: true, color: C.accent1 }); bullets(s, items, x + 0.25, 2.35, w - 0.5, 3.3, { fontSize: 15 });
});
text(s, "판정 결과는 참고 자료이며, 최종 판단은 원문과 책임기술자의 확인을 거친다.", M, 5.4, W - 2 * M, 0.4, { fontSize: 14 });
s = slide("데이터 구축 현황");
[["240", "문서", "신규 102건, 기존 138건"], ["13,156", "조문 조각", "현행 기준 11,735건"], ["19,634", "그래프 노드", "관계 23,918건"], ["678", "정답지 문항", "유스케이스 9종, 사진 문항 80건"]].forEach(([n, a, b], i) => {
  const w = 2.85, x = M + i * (w + 0.243);
  s.addShape(p.ShapeType.rect, { x, y: 1.5, w, h: 1.95, fill: { color: C.background2 }, line: { type: "none" }, objectName: a });
  text(s, n, x + 0.2, 1.6, w - 0.4, 0.75, { fontSize: 34, bold: true, color: C.accent1, valign: "middle" }); text(s, a, x + 0.2, 2.35, w - 0.4, 0.35, { bold: true, fontSize: 15 }); text(s, b, x + 0.2, 2.75, w - 0.4, 0.5, { fontSize: 12 });
});
table(s, ["용도", "저장 위치", "구성", "건수"], [["파인튜닝", "output/datasets/finetune", "SFT, STaR, DPO, RLVR, DAPT", "학습용 질의응답 1,195건, 검증용 71건"], ["검색 RAG", "output/datasets/rag", "조문 단위 본문과 출처", "11,735건"],
  ["벡터 DB", "output/datasets/vector", "bge-m3 임베딩 1,024차원", "11,735건"], ["그래프 DB", "output/datasets/graph", "노드·관계별 CSV", "파일 12개"]], [2.0, 3.4, 3.4, 3.33], 3.85);
uml("유스케이스 다이어그램", "01_usecase", ["설계·시공 검토자: 값의 적합 판정, 조문 검색, 원문 조회", "데이터 관리자: 학습·검색 데이터, 그래프, 정답지 확인", "시스템 운영자: 파이프라인 실행, 성능 평가, 로그 조회, 설정 변경", "사진·PDF 질의는 적합 판정의 확장 유스케이스이다."], 4.2);

// --------------------------------------------------------------- functions
start("기능", 2, "주요 기능과 질의 1건의 처리 절차");
s = slide("기능 목록");
table(s, ["구분", "기능", "내용", "화면"], [
  ["검토", "적합 판정", "적합, 조건부 적합, 부적합, 판단 불가로 구분하고 부족한 조건을 표시", "검토"],
  ["검토", "사진·PDF 질의", "설계 조건표와 시험 성과표의 항목명, 값, 단위를 판독하여 판정에 사용", "검토"],
  ["조회", "조문 검색", "키워드 검색(BM25)과 벡터 검색을 결합하여 현행 기준을 검색", "기준 검색"],
  ["조회", "원문 조회", "인용한 조문 위치에서 문서를 열고, 법령은 법령 사이트의 해당 조문으로 연결", "문서 뷰어"],
  ["데이터", "데이터셋 조회", "파인튜닝, 검색 RAG, 벡터 DB의 레코드를 건별로 표시", "데이터"],
  ["데이터", "그래프 탐색", "온톨로지 구조와 선택한 노드의 1~3단계 이웃을 표시", "데이터"],
  ["평가", "정답지 대조", "문항별 정답, 근거 조문, 시스템별 답변을 비교", "성능 비교"],
  ["운영", "성능 측정", "단계별 응답 시간, 토큰 사용량, 평가 이력을 기록", "측정 로그"],
  ["운영", "화면 설정", "한국어·영어 전환, 라이트·다크 모드, 패널 크기 조정", "전체"]], [1.2, 2.1, 7.2, 1.63], 1.4, { fontSize: 14, rowH: 0.5 });
s = slide("질의 처리 절차");
[["1", "사진 판독", "항목명, 값, 단위를\n텍스트로 변환"], ["2", "질문 해석", "조건과 검토 대상\n값을 추출"], ["3", "조문 검색", "현행 조문 검색,\n참조 조문 추가"], ["4", "판정", "기준값과 입력값을\n코드로 비교"], ["5", "답변 작성", "근거 번호를 포함한\n설명 생성"], ["6", "인용 확인", "인용 번호와 숫자의\n출처 확인"]].forEach(([n, a, b], i) => {
  const w = 1.78, x = M + i * (w + 0.29);
  s.addShape(p.ShapeType.rect, { x, y: 1.6, w, h: 2.1, fill: { color: C.background2 }, line: { type: "none" }, objectName: a });
  text(s, n, x + 0.15, 1.7, 0.5, 0.45, { fontSize: 20, bold: true, color: C.accent2 }); text(s, a, x + 0.15, 2.15, w - 0.3, 0.4, { fontSize: 15, bold: true }); text(s, b, x + 0.15, 2.6, w - 0.3, 0.95, { fontSize: 12 });
  if (i < 5) s.addShape(p.ShapeType.rightArrow, { x: x + w + 0.05, y: 2.55, w: 0.19, h: 0.2, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "순서" });
});
table(s, ["항목", "처리 기준"], [["규칙표에 있는 항목", "도로 구조 규칙의 요구사항 356건을 조건별로 대조하여 판정한다."], ["규칙표에 없는 항목", "언어 모델이 조문에서 기준값을 찾고, 인용문이 원문과 일치할 때 비교한다."], ["조건이 부족한 경우", "판단 불가로 표시하고 필요한 조건을 요청한다. 다음 질의에서 조건을 이어받는다."], ["숫자 처리", "질문에 없는 숫자는 입력값으로 사용하지 않는다."]], [3.0, 9.13], 4.15, { fontSize: 14 });

// ----------------------------------------------------------------- screens
start("화면", 3, "주요 화면의 구성과 사용 방법");
screen("검토 화면", "01_review.png", [[0.205, 0.125, "질문", "예시 질문을 선택하거나 직접 입력한다."], [0.078, 0.23, "처리 단계", "판독, 해석, 검색, 판정 결과를 순서대로 표시한다."], [0.078, 0.42, "판정표", "항목별 결과, 기준값, 근거 조문을 표시한다."], [0.078, 0.6, "답변", "근거 번호(S1)를 선택하면 해당 조문이 열린다."], [0.975, 0.11, "근거 조문", "조문 본문과 원문 연결을 제공한다."], [0.078, 0.92, "입력 영역", "텍스트 입력, 사진·PDF 첨부, 붙여넣기를 지원한다."]], "검토 화면");
screen("사진 질의 화면", "02_photo.png", [[0.385, 0.2, "첨부 사진", "설계 조건표, 시험 성과표, 현장 사진, PDF를 첨부한다."], [0.078, 0.53, "판독 결과", "판독한 항목과 값을 표시한다. 값이 다르면 질문에 정정하여 입력한다."], [0.078, 0.68, "판정표", "판독값을 텍스트 질의와 같은 절차로 판정한다."]], "사진 질의 화면");
screen("기준 검색 화면", "03_search.png", [[0.1, 0.13, "검색어 입력", "기준 이름, 코드, 본문 내용으로 검색한다."], [0.1, 0.27, "검색 결과", "문서명, 조문 번호, 고시일과 주의사항을 표시한다."], [0.1, 0.4, "수식 표시", "한글 수식 글꼴의 문자를 일반 문자로 변환하여 표시한다."], [0.1, 0.77, "원문 연결", "문서 뷰어 또는 고시 게시글을 연다."]], "기준 검색 화면");
screen("문서 뷰어", "04_document.png", [[0.012, 0.5, "목차", "조문 번호와 제목으로 이동한다. 너비를 조정할 수 있다."], [0.31, 0.12, "인용 위치", "인용한 조문으로 이동하고 인용 부분을 강조한다."], [0.73, 0.03, "원본 파일", "수집한 원본 파일과 고시 게시글을 연다. PDF 문서는 해당 쪽을 표시한다."]], "문서 뷰어 화면");
screen("데이터 화면: 데이터셋 조회", "06_dataset.png", [[0.1, 0.22, "파일 선택", "학습용과 검증용 파일을 종류별로 선택한다."], [0.1, 0.36, "검색", "본문과 문서명으로 레코드를 검색한다."], [0.1, 0.5, "레코드", "질문, 답변, 자동 검증 결과, 근거를 펼쳐 표시한다."]], "데이터셋 조회 화면");
screen("데이터 화면: 벡터 검색", "07_vector.png", [[0.1, 0.32, "검색 방식", "문장 의미 또는 글자 일치로 검색한다."], [0.905, 0.43, "유사도", "코사인 유사도 순으로 20건을 표시한다."], [0.1, 0.7, "벡터 정보", "차원, 길이, 앞부분의 값을 표시한다."], [0.1, 0.785, "유사 조문", "선택한 조문과 가까운 조문을 검색한다."]], "벡터 검색 화면");
screen("그래프 화면: 온톨로지 구조", "08_ontology.png", [[0.1, 0.165, "시작 노드 검색", "조문이나 기준 이름으로 시작 노드를 찾는다."], [0.21, 0.51, "노드 종류", "기준, 조문, 수치, 규칙, 검토 항목의 개수를 표시한다."], [0.265, 0.66, "관계 종류", "포함, 참조, 수치 명시, 규칙 연결, 항목, 대체 관계를 표시한다."]], "온톨로지 구조 화면");
screen("그래프 화면: 이웃 노드 탐색", "09_graph.png", [[0.6, 0.115, "단계와 이웃 수", "1~3단계와 노드당 이웃 수를 지정한다."], [0.1, 0.22, "관계 선택", "표시할 관계를 선택한다."], [0.42, 0.44, "노드 조작", "선택하면 연결 노드를 강조하고, 두 번 누르면 이웃을 추가한다."], [0.675, 0.27, "노드 정보", "본문, 관계별 건수, 원문 연결을 표시한다."]], "이웃 노드 탐색 화면");
screen("성능 비교 화면", "10_eval.png", [[0.1, 0.27, "유스케이스", "선택하면 문항 목록으로 이동한다."], [0.52, 0.17, "비교 시스템", "모델 단독, 키워드 RAG, 혼합 RAG, 에이전트를 비교한다."], [0.1, 0.9, "유의성 표시", "기준 시스템과의 차이가 유의하면 *로 표시한다(p < 0.05)."]], "성능 비교 화면");
screen("정답지 상세 화면", "11_answer_key.png", [[0.11, 0.12, "정답과 채점 기준", "문항의 정답과 채점 방법을 표시한다."], [0.57, 0.12, "문항 사진", "사진 문항은 원본 사진을 함께 표시한다."], [0.1, 0.33, "정답 근거", "정답의 출처 조문과 원문을 연다."], [0.11, 0.5, "시스템별 답변", "정오, 응답 시간, 정답 조문의 검색 순위를 표시한다."]], "정답지 상세 화면");
s = slide("측정 로그 및 화면 설정");
[["13_metrics.png", "측정 로그", "단계별 응답 시간, 모델 호출, 최근 요청, 평가 이력을 표시한다."], ["12_dark_en.png", "영어 표시와 다크 모드", "화면 문구와 판정표를 영어로 표시한다. 조문 원문은 한국어로 유지한다."]].forEach(([f, a, b], i) => {
  const w = 5.92, x = M + i * (w + 0.29), h = w * 9 / 16;
  s.addImage({ path: path.join(IMG, f), x, y: 1.5, w, h, altText: a, objectName: a }); s.addShape(p.ShapeType.rect, { x, y: 1.5, w, h, fill: { type: "none" }, line: { color: C.accent5, width: 0.75 }, objectName: "화면 테두리" });
  text(s, a, x, 1.5 + h + 0.2, w, 0.4, { fontSize: 16, bold: true }); text(s, b, x, 1.5 + h + 0.62, w, 0.8, { fontSize: 14 });
});

// ------------------------------------------------------------ architecture
start("아키텍처", 4, "구성 요소, 소프트웨어 구조, 동작 순서, 배포 구성 및 설정 파일");
uml("컴포넌트 다이어그램", "03_component", ["웹 서버는 요청을 받아 에이전트에 전달하고, 처리 결과를 SSE로 전송한다.", "에이전트는 모델 서버, 검색 색인, 그래프 DB를 사용한다.", "데이터 파이프라인은 원문을 수집하여 색인, 그래프, 데이터셋을 생성한다."]);
uml("패키지 다이어그램", "02_package", ["표현 계층은 에이전트 계층과 조회 계층을 호출한다. 역방향 참조는 없다.", "조회 계층은 산출물 파일의 형식을 관리하며 HTTP와 무관하다.", "공통 패키지는 설정, 부품 등록, 측정 로그를 담당한다."]);
s = slide("계층별 역할 (MVC 대응)");
table(s, ["구분", "패키지", "역할"], [
  ["Model: 에이전트", "agent, checker, ontology, retrieval, llm, vision", "질의 처리, 규칙 판정, 조문 검색, 모델 호출"],
  ["Model: 조회", "queries (catalog, datasets, graph, library, reviews)", "산출물과 그래프 DB의 조회"],
  ["Model: 데이터", "pipeline, collectors, adapters, exporters, usecases, graph", "수집, 변환, 데이터셋 생성, 정답지, 평가"],
  ["Controller", "web/routes, web/services, web/conversation", "주소별 요청 처리, 입력값 검사, 응답 형식 변환"],
  ["View", "web/templates, web/static/js, web/i18n", "화면 구성, 화면별 스크립트, 언어 파일"],
  ["공통", "config, registry, telemetry", "JSON 설정, 부품 등록, 측정 로그"]], [2.4, 5.4, 4.33], 1.45, { fontSize: 14, rowH: 0.62 });
uml("클래스 다이어그램: 에이전트", "04_class_agent", ["Agent는 6개 처리 단계를 순서대로 실행한다.", "RuleChecker는 온톨로지의 요구사항으로 판정한다.", "ChatModel, Retriever, GraphStore는 추상 클래스이며 설정으로 구현을 선택한다."], 3.2);
uml("클래스 다이어그램: 확장 구조", "05_class_extension", ["Registry는 이름과 클래스를 연결한다.", "새 구현은 추상 클래스를 상속하고 이름을 등록한다.", "설정 파일에서 사용할 이름을 지정한다.", "적용 패턴: Registry, Strategy, Template Method, Adapter, Decorator"], 5.2);
uml("시퀀스 다이어그램: 질의 처리", "06a_sequence_review", ["사진이 있으면 판독 결과를 질문에 추가한다.", "검색한 조문이 참조하는 조문을 그래프 DB에서 조회하여 근거에 추가한다.", "단계별 결과를 처리 즉시 SSE로 화면에 전송한다.", "판정 단계는 다음 쪽에서 설명한다."], 3.6);
uml("시퀀스 다이어그램: 판정 단계", "06b_sequence_check", ["규칙표 항목은 RuleChecker가 온톨로지의 요구사항으로 판정한다.", "조건이 부족하면 필요한 조건을 반환한다.", "그 밖의 항목은 인용문이 원문과 일치할 때 비교한다.", "비교 연산은 언어 모델을 사용하지 않는다."], 3.6);
s = slide("데이터 파이프라인 구성");
[["수집", "법제처, 국토교통부 원문"], ["문서 정리", "HWPX 변환, 최신판 선별"], ["합성 데이터", "질의응답, 선호 쌍 생성"], ["조문 분할", "조문 단위 분할, 수식 변환"], ["그래프 구축", "FalkorDB 적재"], ["검색 색인", "BM25, 벡터 생성"], ["정답지", "유스케이스별 문항 생성"], ["데이터셋", "용도별 내보내기"], ["성능 평가", "시스템별 채점과 비교"]].forEach(([a, b], i) => {
  const w = 3.75, h = 1.3, x = M + (i % 3) * (w + 0.44), y = 1.5 + Math.floor(i / 3) * (h + 0.35);
  s.addShape(p.ShapeType.rect, { x, y, w, h, fill: { color: C.background2 }, line: { type: "none" }, objectName: a });
  text(s, String(i + 1), x + 0.2, y + 0.15, 0.5, 0.45, { fontSize: 20, bold: true, color: C.accent2 }); text(s, a, x + 0.75, y + 0.18, w - 0.9, 0.4, { fontSize: 16, bold: true }); text(s, b, x + 0.75, y + 0.68, w - 0.9, 0.45, { fontSize: 13 });
  if (i % 3 < 2) s.addShape(p.ShapeType.rightArrow, { x: x + w + 0.1, y: y + 0.52, w: 0.24, h: 0.26, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "순서" });
});
text(s, "각 단계는 설정, 소스 코드, 이전 단계의 지문을 비교하여 변경된 경우에 실행한다.", M, 6.45, W - 2 * M, 0.4, { fontSize: 14 });
uml("시퀀스 다이어그램: 파이프라인 실행", "07_sequence_pipeline", ["지문은 설정값, 관련 소스 파일, 이전 단계의 지문으로 계산한다.", "지문이 같고 산출물이 있으면 해당 단계를 건너뛴다.", "실행 결과와 소요 시간은 state.json과 측정 로그에 저장한다."], 4.4);
uml("배포 다이어그램", "08_deployment", ["웹 서버는 5030 포트로 접속한다.", "질의 응답용 모델 서버와 평가용 모델 서버를 분리하여 운영한다.", "평가용 서버는 성능 평가 시 기동한다.", "모델과 데이터는 내부 서버에 두며, 외부 접속은 원문 수집 시 사용한다."]);
s = slide("설정 파일 구성");
table(s, ["파일", "설정 항목"], [
  ["config/config.json", "실행할 에이전트, 저장 경로, 모델 서버, 검색 방식, 그래프 DB, 비교 시스템, 웹 주소와 포트"],
  ["config/agents/road.json", "제목, 안내 문구, 예시 질문, 프롬프트, 동의어, 분야별 데이터 경로, 영어 용어"],
  ["config/web.json", "탭 구성, 색상, 글꼴, 패널 크기, 조회 건수, 그래프 모양과 단계, 데이터셋 표시 항목"],
  ["config/sources.json", "원문 수집 대상과 수집 방식"],
  ["config/ontology/road.json", "검토 항목, 적용 조건, 규칙표"],
  ["config/usecases/*.json", "유스케이스별 문항 생성 방식과 채점 방식"],
  ["config/glyphs.json", "수식 글꼴 문자 대응표"]], [3.6, 8.53], 1.45, { fontSize: 14, rowH: 0.55 });
text(s, "에이전트 프로필의 settings 항목으로 다른 파일의 값을 변경할 수 있다. 예: \"web.limits.page_size\": 50", M, 6.45, W - 2 * M, 0.4, { fontSize: 14 });
s = slide("기술 스택");
table(s, ["구분", "적용 기술", "용도"], [["에이전트", "LangGraph", "처리 단계 실행"], ["언어 모델", "vLLM, Qwen3.8 27B", "값 추출, 답변 작성. OpenAI 호환 서버로 교체 가능"], ["사진 판독", "Ollama, Qwen3-VL 30B", "사진과 PDF의 항목 판독"], ["임베딩", "Ollama, bge-m3", "벡터 검색"], ["그래프 DB", "FalkorDB", "조문 참조, 규칙, 수치 관계 저장"], ["키워드 검색", "BM25 (2음절 단위)", "한국어 조문 검색"], ["웹", "Flask, SSE, JavaScript", "화면과 API. 외부 CDN 미사용"], ["문서 처리", "PyMuPDF, pyhwp", "PDF와 HWP 본문 추출"], ["시험", "pytest", "단위 시험, 통합 시험"]], [2.4, 4.4, 5.33], 1.4, { fontSize: 14, rowH: 0.5 });

// -------------------------------------------------------------- evaluation
start("평가 및 운영", 5, "성능 평가 결과, 시험 결과, 제한사항, 운영 및 확장 절차");
const SCORE = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "..", "output", "evaluation", "summary.json"))), at = (u, y) => +(SCORE.table.find(c => c.usecase === u && c.system === y).accuracy * 100).toFixed(1);
const NAMES = [["all", "전체 (678)"], ["uc_design_check", "도로 설계값 판정 (93)"], ["uc_design_limit", "도로 기준값 조회 (76)"], ["uc_image_design", "사진: 설계 조건표 (40)"], ["uc_image_quality", "사진: 품질 성과표 (40)"], ["uc_field_question", "현장 질문 (80)"], ["uc_spec_limit", "KDS/KCS 기준값 (129)"], ["uc_spec_verdict", "KDS/KCS 적합 판정 (124)"]];
s = slide("성능 평가 결과");
const SYS = [["model_only", "모델 단독", C.accent5], ["rag_bm25", "키워드 RAG", C.accent3], ["agent", "에이전트", C.accent1]];
s.addChart(p.charts.BAR, SYS.map(([k, n]) => ({ name: n, labels: NAMES.map(x => x[1]), values: NAMES.map(x => at(x[0], k)) })), { x: M, y: 1.35, w: 8.3, h: 5.5, barDir: "bar", barGrouping: "clustered", barGapWidthPct: 45, chartColors: SYS.map(x => x[2]),
  catAxisOrientation: "maxMin", valAxisMinVal: 0, valAxisMaxVal: 100, valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showValue: true, dataLabelFormatCode: "0.0", dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelFontFace: "+mn-lt", dataLabelColor: C.text1,
  catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: C.text1, showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: "+mn-lt", legendColor: C.text1, showTitle: true, title: "유스케이스별 정답률 (%), 괄호는 문항 수", titleFontSize: 13, titleFontFace: "+mn-lt", titleColor: C.text1, altText: "유스케이스별 정답률" });
s.addShape(p.ShapeType.rect, { x: 9.2, y: 1.4, w: W - M - 9.2, h: 5.4, fill: { color: C.background2 }, line: { type: "none" }, objectName: "설명 영역" });
bullets(s, [`전체 정답률: 에이전트 ${at("all", "agent")}%, 키워드 RAG ${at("all", "rag_bm25")}%, 모델 단독 ${at("all", "model_only")}%`, "에이전트와 키워드 RAG의 전체 정답률 차이는 통계적으로 유의하다(p < 0.05).", "도로 설계값 판정과 사진 설계 조건표에서 차이가 유의하다.", `KDS/KCS 적합 판정은 에이전트 ${at("uc_spec_verdict", "agent")}%, 키워드 RAG ${at("uc_spec_verdict", "rag_bm25")}%이며 차이는 유의하지 않다.`, "도로 규칙 문항의 정답은 에이전트와 같은 규칙표에서 생성하였다.", `참조 조문 문항(15건)은 에이전트 ${at("uc_cross_reference", "agent")}%이다.`], 9.4, 1.6, W - M - 9.6, 5.0, { fontSize: 13 });
s = slide("시험 결과 및 제한사항");
text(s, "시험 결과", M, 1.45, 5.8, 0.4, { fontSize: 18, bold: true, color: C.accent1 });
table(s, ["구분", "결과"], [["자동 시험", "153건 통과 (판정, 해석, 검색, 그래프, 데이터셋, 웹 API, 설정)"], ["화면 확인", "주요 화면의 조작을 브라우저에서 확인. 자동 화면 시험은 미작성"], ["성능 평가", "678문항, 5개 구성, 오류 0건"]], [1.5, 4.3], 1.95, { fontSize: 13 });
text(s, "제한사항", 6.93, 1.45, 5.8, 0.4, { fontSize: 18, bold: true, color: C.accent1 });
bullets(s, ["KDS/KCS 정답지는 담당자 검수를 거치지 않았다.", "KDS 44 선형·포장 본문은 국가건설기준센터 API 키가 있어야 수집할 수 있다.", "사진 문항은 양식을 그려 생성한 이미지이다. 실제 현장 사진의 정확도는 측정하지 않았다.", "재평가의 사진 판독 322회 중 8회(2.5%)는 모델 출력 한도에 도달하여 결과를 얻지 못하였다.", "영어 질의의 정확도는 측정하지 않았다.", "파인튜닝 데이터는 생성하였으나 학습은 실행하지 않았다.", "웹 화면에 사용자 인증 기능이 없다. 내부망에서 사용한다."], 6.93, 1.95, 5.8, 4.8, { fontSize: 14 });
s = slide("운영 및 확장 절차");
table(s, ["작업", "명령"], [["데이터 구축", "python run.py pipeline"], ["상태 확인", "python run.py status"], ["웹 서버 기동", "python run.py web"], ["성능 평가", "scripts/serve_batch.sh start\npython run.py pipeline --only evaluate"], ["시험 실행", "python -m pytest -q"]], [1.7, 4.1], 1.95, { fontSize: 13 });
text(s, "운영 명령", M, 1.45, 5.8, 0.4, { fontSize: 18, bold: true, color: C.accent1 });
text(s, "확장 방법", 6.93, 1.45, 5.8, 0.4, { fontSize: 18, bold: true, color: C.accent1 });
table(s, ["대상", "작업 내용"], [["다른 분야 적용", "config/agents에 프로필을 추가하고 --agent로 실행"], ["자료 출처", "sources.json에 항목 추가"], ["유스케이스", "config/usecases에 JSON 파일 추가"], ["검색기, 그래프 DB", "추상 클래스를 상속한 클래스 1개를 등록"], ["화면 항목", "web.json 수정"], ["표시 언어", "web/i18n에 언어 파일 추가"]], [1.9, 3.9], 1.95, { x: 6.93, fontSize: 13 });

(async () => { await p.writeFile({ fileName: OUT }); await applyTheme(OUT, THEME); console.log("written", OUT); })();
