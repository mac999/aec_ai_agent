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
  $(".foot", el).innerHTML = s.done ? footer(s.done) : "";
}

/* ask */
async function ask(q) {
  const files = shots; shots = []; drawShots();
  $("#empty")?.remove();
  $("#log").insertAdjacentHTML("beforeend", `<div class="user"></div>
    <div class="reply"><div class="steps"></div><div class="rd"></div><div class="vt"></div><div class="body"></div><div class="foot"></div></div>`);
  const mine = [...document.querySelectorAll(".user")].pop();
  mine.append(...files.map(preview), q);
  const log = $("#log"), s = {steps: {}, reading: null, verdicts: [], text: "", error: null, done: null}, reply = {el: log.lastElementChild, s};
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
    done(d) { context = d.context; turns = [...turns, d.turn].slice(-VIEW.limits.history_turns); s.done = d; paint(reply); },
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
  $("#send").disabled = false;
}
$("#ask").onsubmit = e => { e.preventDefault(); const q = $("#q").value.trim(); if ((q || shots.length) && !$("#send").disabled) { $("#q").value = ""; ask(q); } };
$("#q").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#ask").requestSubmit(); } };
$(".samples").onclick = e => { if (e.target.closest("button")) ask(e.target.textContent); };
const drawSamples = () => { if ($(".samples")) $(".samples").innerHTML = pack().samples.map(x => `<button>${esc(x)}</button>`).join(""); };
onLanguage.push(() => { drawSamples(); drawSide(); drawShots(); replies.forEach(paint); });
