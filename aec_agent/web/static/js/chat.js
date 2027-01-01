"use strict";
/* Questions, answers and the source panel. */
let context = {}, turns = [];      // sent back with the next question; the server keeps neither

document.addEventListener("click", e => {
  const c = e.target.closest("[data-cite]");
  if (!c) return;
  const d = document.getElementById("src-" + c.dataset.cite);
  if (!d) return;
  document.querySelectorAll(".src.hit").forEach(x => x.classList.remove("hit"));
  d.open = true; d.classList.add("hit"); d.scrollIntoView({behavior: "smooth", block: "nearest"});
});

/* reference graph: cited clauses on the left, what they point to on the right */
let graphFor = 0;
async function drawGraph(sources) {
  const box = $("#graph"), turn = ++graphFor;
  const ids = [...new Set(sources.map(s => `clause:${s.doc_id}#${s.clause || s.id}`))].slice(0, VIEW.references.clauses);
  try {
    const g = await getJson("/api/graph?" + ids.map(i => "id=" + encodeURIComponent(i)).join("&"));
    if (turn !== graphFor) return;      // a newer question took over
    const node = Object.fromEntries(g.nodes.map(n => [n.id, n]));
    const edges = g.edges.filter(e => e.rel === VIEW.references.relation).slice(0, VIEW.references.drawn);
    if (!edges.length) { box.innerHTML = `<span class="dim">${t("graph.none")}</span>`; return; }
    const left = [...new Set(edges.map(e => e.src))], right = [...new Set(edges.map(e => e.dst))];
    const h = Math.max(left.length, right.length) * 44 + 10;
    const y = (a, i) => (i + .5) * h / a.length;
    const name = n => n.label === "Clause" ? [(n.doc_title || "").slice(0, 16), `${n.no} ${n.title}`.slice(0, 15)] : [n.title.slice(0, 16), t(n.in_corpus ? "graph.whole" : "graph.absent")];
    const text = (id, x, yy) => { const [a, b] = name(node[id]); return `<g><title>${esc(node[id].doc_title || "")} ${esc(node[id].no || "")} ${esc(node[id].title)}</title><text x="${x}" y="${yy - 3}">${esc(a)}</text><text x="${x}" y="${yy + 11}" style="fill:var(--fg2)">${esc(b)}</text></g>`; };
    box.innerHTML = `<svg viewBox="0 0 344 ${h}" width="100%" role="img" aria-label="${t("graph.label")}">
      <defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--accent)"/></marker></defs>` +
      edges.map(e => `<line x1="140" y1="${y(left, left.indexOf(e.src))}" x2="198" y2="${y(right, right.indexOf(e.dst))}" stroke="var(--accent)" marker-end="url(#arr)"/>`).join("") +
      left.map((id, i) => text(id, 0, y(left, i))).join("") + right.map((id, i) => text(id, 204, y(right, i))).join("") + "</svg>";
  } catch { box.textContent = t("graph.failed"); }
}

/* attachments */
let shots = [];
function addFiles(files) {
  shots = [...shots, ...[...files].filter(f => /^image\/|\/pdf$/.test(f.type))].slice(0, SETUP.maxFiles);
  drawShots();
}
function drawShots() {
  const box = $("#shots");
  box.querySelectorAll("img").forEach(i => URL.revokeObjectURL(i.src));
  box.hidden = !shots.length;
  box.replaceChildren(...shots.map((f, i) => {
    const fig = document.createElement("figure"), x = document.createElement("button");
    fig.append(preview(f), x); x.textContent = "×"; x.title = t("attach.remove");
    x.onclick = () => { shots.splice(i, 1); drawShots(); };
    return fig;
  }));
}
function preview(f) {
  const el = document.createElement(f.type.startsWith("image/") ? "img" : "div");
  if (el.tagName === "IMG") { el.src = URL.createObjectURL(f); el.alt = f.name; } else { el.className = "pdf"; el.textContent = f.name; }
  return el;
}
$("#attach").onclick = () => $("#file").click();
$("#file").onchange = e => { addFiles(e.target.files); e.target.value = ""; };
$("#q").addEventListener("paste", e => { if (e.clipboardData.files.length) { e.preventDefault(); addFiles(e.clipboardData.files); } });
const talk = $(".talk");
talk.ondragover = e => { e.preventDefault(); talk.classList.add("drop"); };
talk.ondragleave = () => talk.classList.remove("drop");
talk.ondrop = e => { e.preventDefault(); talk.classList.remove("drop"); addFiles(e.dataTransfer.files); };

function readingBox(r) {
  if (!r.ok) return `<div class="box read v bad">${t("read.failed")}</div>`;
  const rows = r.fields.map(x => `<dt>${esc(x.name)}</dt><dd><b>${esc(x.value)} ${x.value.endsWith(x.unit) ? "" : esc(x.unit)}</b></dd>`).join("");
  return `<div class="box read"><b>${t("read.title")}</b> <span class="dim">${t("read.hint")}</span>
    ${rows ? `<dl>${rows}</dl>` : ""}${r.scene ? `<div>${esc(r.scene)}</div>` : ""}
    ${r.unclear.length ? `<div class="caution">${esc(t("read.unclear", {s: r.unclear.join(", ")}))}</div>` : ""}</div>`;
}

/* The side panel shows the sources of the latest question. */
let side = null;
function drawSide() {
  $("#sources").className = side ? "" : "dim"; $("#graph").className = "dim";
  if (!side) { $("#sources").textContent = t("sources.empty"); $("#graph").textContent = t("graph.empty"); return; }
  const open = new Set([...document.querySelectorAll("#sources details[open]")].map(d => d.id));
  $("#sources").innerHTML = side.map(sourceItem).join("");
  document.querySelectorAll("#sources details").forEach(d => d.open = open.has(d.id));
  drawGraph(side);
}

/* One reply: state in, markup out, so a language switch only repaints. The written answer keeps its language. */
const replies = [];
function stepList(s) {
  return Object.values(s.steps).map(d => `<span class="step${d.status === "start" ? " run" : ""}">${t("step." + d.step)}${d.detail ? " · " + esc((["translate", "context"].includes(d.step) ? d.detail : tr(d.detail)).slice(0, VIEW.limits.step_detail_chars)) : ""}</span>`).join("");
}
function footer(d) {
  const c = d.checks, flag = (list, bad, none) => list.length ? `<span class="bad">${esc(t(bad, {s: list.join(", ")}))}</span>` : t(none);
  const cautions = [...new Set(d.sources.filter(s => s.caution && c.cited.includes(s.cite)).map(s => s.caution))];
  return [t("foot.cited", {n: c.cited.length}), flag(c.ghost, "foot.ghost", "foot.ghost0"), flag(c.unsupported_numbers, "foot.loose", "foot.loose0"), sec(d.perf.seconds, 1)].join(" · ") +
    cautions.map(x => `<br><span class="caution">${esc(t("foot.caution", {s: tr(x)}))}</span>`).join("") +
    (d.absent.length ? `<br>${esc(t("foot.absent", {s: d.absent.join(", ")}))}` : "");
}
function paint({el, s}) {
  $(".steps", el).innerHTML = stepList(s);
  $(".rd", el).innerHTML = s.reading ? readingBox(s.reading) : "";
  $(".vt", el).innerHTML = verdictTable(s.verdicts);
  $(".body", el).innerHTML = render(s.text) + (s.error ? `<p class="v bad">${esc(s.error())}</p>` : "");
  $(".foot", el).innerHTML = s.done ? footer(s.done) + `<div class="exports">${["docx", "pdf"].map(f => `<button type="button" class="plain" data-export="${f}">${t("export." + f)}</button>`).join("")}</div>` : "";
}

/* ask */
async function ask(q) {
  const files = shots; shots = []; drawShots();
  $("#empty")?.remove();
  $("#log").insertAdjacentHTML("beforeend", `<div class="user"></div>
    <div class="reply"><div class="steps"></div><div class="rd"></div><div class="vt"></div><div class="body"></div><div class="foot"></div></div>`);
  const mine = [...document.querySelectorAll(".user")].pop();
  mine.append(...files.map(preview), q);
  const log = $("#log"), s = {steps: {}, reading: null, verdicts: [], text: "", error: null, done: null}, reply = {el: log.lastElementChild, s, q};
  replies.push(reply);
  let stick = true;
  log.onscroll = () => stick = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
  const follow = () => { if (stick) log.scrollTop = log.scrollHeight; };
  $("#send").disabled = true;
  follow();
  const on = {
    step(d) { s.steps[d.step] = d; $(".steps", reply.el).innerHTML = stepList(s); },
    reading(d) { s.reading = d; paint(reply); },
    sources(d) { side = d; drawSide(); },
    verdicts(d) { s.verdicts = d; paint(reply); },
    token(d) { s.text += d; $(".body", reply.el).innerHTML = render(s.text); },
    done(d) { context = d.context; turns = [...turns, d.turn].slice(-VIEW.limits.history_turns); s.done = d; paint(reply); saveChat(); },
    error(d) { s.error = () => has(d.message) ? t(d.message, d.vars) : tr(d.message); paint(reply); },
  };
  try {
    const form = new FormData();
    form.append("question", q); form.append("context", JSON.stringify(context)); form.append("history", JSON.stringify(turns)); form.append("lang", lang);
    files.forEach(f => form.append("image", f));
    const r = await fetch("/api/ask", files.length ? {method: "POST", body: form}
      : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({question: q, context, history: turns, lang})});
    if (!r.ok) { const e = await r.json().catch(() => ({})); on.error({message: e.error || "error.request", vars: e.vars}); $("#send").disabled = false; return; }
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    for (let buf = "", x; !(x = await reader.read()).done;) {
      buf += x.value;
      for (let i; (i = buf.indexOf("\n\n")) >= 0; buf = buf.slice(i + 2)) {
        const m = buf.slice(0, i).match(/^event: (\w+)\ndata: ([\s\S]*)$/);
        if (m) { on[m[1]]?.(JSON.parse(m[2])); follow(); }
      }
    }
  } catch { on.error({message: "error.network"}); }
  $("#send").disabled = false; drawReady();
}
$("#ask").onsubmit = e => { e.preventDefault(); const q = $("#q").value.trim(); if ((q || shots.length) && !$("#send").disabled && ready) { $("#q").value = ""; ask(q); } };
$("#q").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#ask").requestSubmit(); } };
$(".samples").onclick = e => { if (e.target.closest("button") && ready && !$("#send").disabled) ask(e.target.textContent); };
const drawSamples = () => { if ($(".samples")) $(".samples").innerHTML = pack().samples.map(x => `<button>${esc(x)}</button>`).join(""); };
onLanguage.push(() => { drawSamples(); drawSide(); drawShots(); replies.forEach(paint); drawSaved(); drawReady(); batches.forEach(drawBatch); });

/* Models still loading: questions wait until the server says they answer. */
let ready = false, readyState = null;
function drawReady() {
  const r = readyState, box = $("#ready");
  box.className = !r ? "down" : r.ready ? "" : "wait";
  box.textContent = !r ? t("ready.down") : r.ready ? "" : t("ready.wait", {n: r.waited});
  $("#send").disabled = !ready || replies.some(x => !x.s.done && !x.s.error);
}
async function pollReady() {
  try { readyState = await getJson("/api/ready"); } catch { readyState = null; }
  ready = !!readyState?.ready; drawReady();
  if (!ready) setTimeout(pollReady, VIEW.readiness.poll_ms);
}
pollReady();

/* Report files of one answer. */
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-export]");
  if (!b) return;
  const reply = replies.find(r => r.el.contains(b)), d = reply?.s.done;
  if (!d) return;
  const turn = {question: d.turn?.question || reply.q, answer: reply.s.text, verdicts: reply.s.verdicts, sources: d.sources};
  b.disabled = true;
  try {
    const r = await fetch("/api/report", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({format: b.dataset.export, lang, turn})});
    if (!r.ok) throw Error(r.status);
    download(await r.blob(), `review.${b.dataset.export}`);
  } catch { b.textContent = t("export.failed"); }
  b.disabled = false;
});
function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* Chats kept in this browser only. */
let chatId = null;
const loadChats = () => { try { return JSON.parse(store.get("chats") || "[]"); } catch { return []; } };
function saveChat() {
  const done = replies.filter(r => r.s.done);
  if (!done.length) return;
  chatId ??= Date.now().toString(36);
  const chat = {id: chatId, at: new Date().toISOString().slice(0, 16).replace("T", " "), title: cut(done[0].q || t("step.look"), 40), turns, context,
    replies: done.map(r => ({q: r.q, s: {steps: r.s.steps, reading: r.s.reading, verdicts: r.s.verdicts, text: r.s.text, done: r.s.done}}))};
  let all = [chat, ...loadChats().filter(c => c.id !== chatId)].slice(0, VIEW.limits.saved_chats);
  for (; all.length; all.pop()) {            // the browser's quota: drop the oldest until it fits
    try { localStorage.setItem("aec.chats", JSON.stringify(all)); break; } catch { /* full */ }
  }
  drawSaved();
}
function drawSaved() {
  const all = loadChats();
  $("#saved").title = t("chat.saved_hint", {n: VIEW.limits.saved_chats});
  $("#saved").innerHTML = `<option value="">${esc(t(all.length ? "chat.saved" : "chat.saved_none"))}</option>` +
    all.map(c => `<option value="${esc(c.id)}"${c.id === chatId ? " selected" : ""}>${esc(c.at)} · ${esc(c.title)}</option>`).join("");
}
function clearChat() {
  replies.length = 0; batches.length = 0; turns = []; context = {}; chatId = null; side = null;
  $("#log").innerHTML = ""; drawSide(); drawReady();
}
$("#new-chat").onclick = () => { clearChat(); drawSaved(); location.reload(); };
$("#saved").onchange = e => {
  const c = loadChats().find(x => x.id === e.target.value);
  if (!c) return;
  clearChat(); chatId = c.id; turns = c.turns || []; context = c.context || {};
  for (const r of c.replies) {
    $("#log").insertAdjacentHTML("beforeend", `<div class="user"></div><div class="reply"><div class="steps"></div><div class="rd"></div><div class="vt"></div><div class="body"></div><div class="foot"></div></div>`);
    [...document.querySelectorAll(".user")].pop().append(r.q);
    const reply = {el: $("#log").lastElementChild, s: {...r.s, error: null}, q: r.q};
    replies.push(reply); paint(reply);
  }
  $("#log").insertAdjacentHTML("beforeend", `<p class="note">${esc(t("chat.restored"))}</p>`);
  side = c.replies.at(-1)?.s.done?.sources || null; drawSide(); drawSaved(); drawReady();
};
drawSaved();

/* Batch review: a spreadsheet of values, judged row by row. */
const batches = [];
function drawBatch(b) {
  const done = b.rows.filter(Boolean).length;
  b.el.innerHTML = `<b>${esc(t("batch.title", {done, n: b.questions.length}))}</b><div class="bar"><i style="width:${b.questions.length ? 100 * done / b.questions.length : 0}%"></i></div>` +
    (b.error ? `<p class="v bad">${esc(b.error)}</p>` : "") +
    `<div class="box scroll"><table><tr><th>${t("batch.no")}</th><th>${t("batch.question")}</th><th>${t("batch.result")}</th><th>${t("batch.reason")}</th></tr>` +
    b.questions.map((q, i) => { const r = b.rows[i]; const vs = r?.verdicts?.length ? r.verdicts : [{verdict: r ? (r.error ? t("batch.row_failed") : tr("수치 판정 없음")) : "…"}];
      return vs.map((v, j) => `<tr>${j ? "<td></td><td></td>" : `<td>${i + 1}</td><td>${esc(q)}</td>`}<td class="v ${VIEW.verdict_styles[v.verdict] || ""}">${esc(tr(v.verdict))}${v.item ? `<div class="dim">${esc(tr(v.item))} ${esc(v.value || "")}</div>` : ""}</td><td>${esc(tr(v.reason || ""))}<div class="dim">${esc(v.clause || "")}</div></td></tr>`).join(""); }).join("") +
    `</table></div>` + (b.finished ? `<button type="button" class="plain" data-batch-xlsx>${t("batch.download")}</button>` : "");
  const x = $("[data-batch-xlsx]", b.el);
  if (x) x.onclick = async () => {
    const r = await fetch("/api/batch/xlsx", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({lang, rows: b.questions.map((q, i) => ({question: q, ...(b.rows[i] || {})}))})});
    if (r.ok) download(await r.blob(), "batch_review.xlsx");
  };
}
$("#batch").title = t("batch.hint", {n: VIEW.limits.batch_rows});
$("#batch").onclick = () => $("#batch-file").click();
$("#batch-file").onchange = async e => {
  const f = e.target.files[0]; e.target.value = "";
  if (!f || !ready) return;
  $("#empty")?.remove();
  $("#log").insertAdjacentHTML("beforeend", `<div class="user"></div><div class="reply batch"></div>`);
  [...document.querySelectorAll(".user")].pop().append(`${t("batch.button")}: ${f.name}`);
  const b = {el: $("#log").lastElementChild, questions: [], rows: [], error: "", finished: false};
  batches.push(b); drawBatch(b);
  $("#send").disabled = true; $("#batch").disabled = true;
  try {
    const form = new FormData(); form.append("table", f);
    const r = await fetch("/api/batch", {method: "POST", body: form});
    if (!r.ok) { const x = await r.json().catch(() => ({})); throw Error(x.error || "error.request"); }
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    for (let buf = "", x; !(x = await reader.read()).done;) {
      buf += x.value;
      for (let i; (i = buf.indexOf("\n\n")) >= 0; buf = buf.slice(i + 2)) {
        const m = buf.slice(0, i).match(/^event: (\w+)\ndata: ([\s\S]*)$/);
        if (!m) continue;
        const d = JSON.parse(m[2]);
        if (m[1] === "rows") b.questions = d;
        if (m[1] === "row") b.rows[d.i] = d;
        if (m[1] === "done") b.finished = true;
        drawBatch(b);
      }
    }
  } catch (err) { b.error = has(err.message) ? t(err.message) : t("error.network"); drawBatch(b); }
  $("#batch").disabled = false; drawReady();
};
