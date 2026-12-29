"use strict";
/* Pipeline editor. LiteGraph draws the stages and their links; settings are ordinary form fields beside it.
   What is edited is the flow itself, {stages, links}, as stored in config/flows. */
const FLOW = {name: "", flow: null, base: "", status: {}, problems: [], catalog: {}, names: [], run: null, seen: 0, timer: 0, saved: ""};
const flowState = s => ({running: "running", waiting: "waiting", failed: "failed", stopped: "stopped"}[FLOW.run?.stages[s]?.status] && FLOW.run.flow === FLOW.name
  ? FLOW.run.stages[s].status : FLOW.status[s]?.status || "pending");
const FLOW_COLORS = {done: "--good", stale: "--warn", pending: "--unk", waiting: "--unk", stopped: "--unk", running: "--n-Clause", failed: "--bad"};
const cssColor = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const flowChanged = () => FLOW.flow && JSON.stringify(currentFlow()) !== FLOW.saved;
const stageTime = s => s >= 90 ? t("flow.minutes", {n: num(Math.round(s / 60))}) : sec(s, 1);
async function postJson(url, data = {}) {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)}), d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(Error(d.error || r.status), {text: flowMessage({code: d.error || "flow.failed", ...d.info})});
  return d;
}
const flowMessage = p => t(p.code, {...p, stage: p.stage ? named("stage", p.stage) : "", need: p.need ? (has("stage." + p.need) ? t("stage." + p.need) : word(p.need)) : "", key: p.key && has("set." + p.key) ? t("set." + p.key) : p.key});
function flowSay(text, bad = false) { const e = $("#flow-note"); e.textContent = text; e.className = bad ? "bad" : ""; }

/* ---- canvas ---- */
let board = null, sheet = null;
function makeBoard() {
  const canvas = $("#flow-canvas"), box = canvas.parentElement;
  LiteGraph.registered_node_types = {};
  for (const {stage, needs} of Object.values(FLOW.catalog)) {
    class Node extends LGraphNode {
      constructor() {
        super(stage);
        needs.forEach(n => this.addInput(n, n));
        this.addOutput("", stage);
        this.size = [180, Math.max(1, needs.length) * 20 + 34];
        this.resizable = false; this.stage = stage;
      }
      onDrawForeground(ctx) {
        const state = flowState(stage), y = this.size[1] - 10, n = Object.keys(this.settings || {}).length, x = FLOW.status[stage];
        this.boxcolor = cssColor(FLOW_COLORS[state]);
        ctx.font = "12px " + VIEW.font; ctx.textAlign = "left";
        ctx.fillStyle = cssColor(FLOW_COLORS[state]); ctx.fillText(t("status." + state), 12, y);
        ctx.textAlign = "right"; ctx.fillStyle = cssColor("--fg2");
        ctx.fillText(n ? t("flow.changed", {n}) : state === "done" && x?.seconds ? stageTime(x.seconds) : "", this.size[0] - 12, y);
      }
    }
    Node.title = stage;
    LiteGraph.registerNodeType("stage/" + stage, Node);
  }
  sheet = new LGraph();
  board = new LGraphCanvas(canvas, sheet, {autoresize: false});
  Object.assign(board, {allow_searchbox: false, render_info: false, show_info: false, render_shadows: false, background_image: null, render_canvas_border: false,
    render_connection_arrows: false, always_render_background: true, connections_width: 1.6, render_connections_border: false, links_render_mode: LiteGraph.SPLINE_LINK, round_radius: 7, render_link_tooltip: false});
  Object.defineProperty(board, "highlighted_links", {get: () => ({}), set() {}});     // it paints them white, lost on a light page
  board.ds.min_scale = .3; board.ds.max_scale = 2;
  board.processContextMenu = board.showLinkMenu = board.copyToClipboard = board.pasteFromClipboard = board.onShowNodePanel = () => {};
  /* Sharp on dense screens: more pixels, same coordinates. */
  board.ds.toCanvasContext = function (ctx) { const d = devicePixelRatio || 1; ctx.scale(d * this.scale, d * this.scale); ctx.translate(this.offset[0], this.offset[1]); };
  board.onSelectionChange = drawFlowSide;
  board.onNodeMoved = flowTouched;
  sheet.onNodeRemoved = () => { if (!makeBoard.loading) flowTouched(); };
  sheet.onConnectionChange = () => { if (!makeBoard.loading) flowTouched(); };
  const fit = () => {
    const d = devicePixelRatio || 1, w = box.clientWidth, h = box.clientHeight;
    if (!w || !h) return;
    canvas.style.width = w + "px"; canvas.style.height = h + "px";
    for (const c of new Set([canvas, board.bgcanvas])) { c.width = w * d; c.height = h * d; }
    board.setDirty(true, true); board.draw(true, true);
  };
  new ResizeObserver(fit).observe(box);
  new MutationObserver(paintBoard).observe(document.documentElement, {attributeFilter: ["data-theme"]});
  box.ondragover = e => { if (e.dataTransfer.types.includes("text/stage")) e.preventDefault(); };
  box.ondrop = e => { const s = e.dataTransfer.getData("text/stage"); if (s) { e.preventDefault(); addStage(s, board.convertEventToCanvasOffset(e)); } };
  fit();
}
function paintBoard() {
  if (!board) return;
  const c = cssColor;
  Object.assign(LiteGraph, {NODE_TEXT_COLOR: c("--fg"), NODE_TITLE_COLOR: c("--fg"), NODE_SELECTED_TITLE_COLOR: c("--fg"), NODE_DEFAULT_COLOR: c("--soft"), NODE_DEFAULT_BGCOLOR: c("--panel"),
    NODE_BOX_OUTLINE_COLOR: c("--accent"), LINK_COLOR: c("--fg2"), CONNECTING_LINK_COLOR: c("--accent"), NODE_DEFAULT_BOXCOLOR: c("--unk"), NODE_TITLE_HEIGHT: 28, NODE_TITLE_TEXT_Y: 19, NODE_TEXT_SIZE: 14, NODE_SUBTEXT_SIZE: 12});
  LGraphCanvas.link_type_colors = Object.fromEntries(Object.keys(FLOW.catalog).map(s => [s, c("--fg2")]));
  board.clear_background_color = c("--bg"); board.node_title_color = c("--fg"); board.default_link_color = c("--fg2");
  board.title_text_font = "600 14px " + VIEW.font; board.inner_text_font = "12px " + VIEW.font;
  board.default_connection_color = {input_off: c("--unk"), input_on: c("--accent"), output_off: c("--unk"), output_on: c("--accent")};
  for (const n of sheet._nodes) {
    n.title = t("stage." + n.stage); n.color = c("--soft"); n.bgcolor = c("--panel");
    n.inputs?.forEach(i => i.label = t("stage." + i.name));
  }
  board.setDirty(true, true);
}
/* Below 0.6 LiteGraph leaves out the names of the inputs, so fitting stops there. */
function fitBoard() {
  const b = $("#flow-canvas").parentElement, ns = sheet._nodes;
  if (!ns.length || !b.clientWidth) return;
  const x0 = Math.min(...ns.map(n => n.pos[0])), y0 = Math.min(...ns.map(n => n.pos[1])) - 30, x1 = Math.max(...ns.map(n => n.pos[0] + n.size[0])), y1 = Math.max(...ns.map(n => n.pos[1] + n.size[1]));
  const k = Math.min(1.2, Math.max(.6, Math.min((b.clientWidth - 40) / (x1 - x0), (b.clientHeight - 40) / (y1 - y0))));
  board.ds.scale = k; board.ds.offset = [b.clientWidth / k / 2 - (x0 + x1) / 2, b.clientHeight / k / 2 - (y0 + y1) / 2];
  board.setDirty(true, true);
}
const stageNode = s => sheet._nodes.find(n => n.stage === s);
const chosenStage = () => Object.values(board?.selected_nodes || {})[0]?.stage;

/* ---- flow <-> canvas ---- */
function currentFlow() {
  const stages = {}, links = [];
  for (const s of Object.keys(FLOW.catalog)) { const n = stageNode(s); if (n) stages[s] = {pos: n.pos.length ? [Math.round(n.pos[0]), Math.round(n.pos[1])] : [0, 0], settings: n.settings}; }
  for (const s of Object.keys(stages)) stageNode(s).inputs?.forEach((x, i) => { const from = stageNode(s).getInputNode(i); if (from) links.push([from.stage, s]); });
  return {stages, links};
}
function showFlow(name, d) {
  makeBoard.loading = true;
  sheet.clear(); board.deselectAllNodes();
  for (const [s, x] of Object.entries(d.flow.stages)) placeStage(s, x.pos, x.settings);
  for (const [a, b] of d.flow.links) stageNode(a).connect(0, stageNode(b), FLOW.catalog[b].needs.indexOf(a));
  makeBoard.loading = false;
  Object.assign(FLOW, {name, flow: d.flow, status: d.status, problems: d.problems});
  FLOW.saved = JSON.stringify(currentFlow());
  paintBoard(); drawFlowBar(); drawPalette(); drawFlowSide();
}
function placeStage(s, pos, settings = {}) {
  const n = LiteGraph.createNode("stage/" + s);
  n.pos = [...pos]; n.settings = {...settings};
  sheet.add(n);
  return n;
}
function addStage(s, pos) {
  if (stageNode(s)) return;
  if (!pos) { const b = $("#flow-canvas").parentElement; pos = [b.clientWidth / 2 / board.ds.scale - board.ds.offset[0] - 90, b.clientHeight / 2 / board.ds.scale - board.ds.offset[1] - 30]; }
  const n = placeStage(s, pos);
  paintBoard(); board.selectNode(n); flowTouched();
}
function linkNeed(s, need) { stageNode(need).connect(0, stageNode(s), FLOW.catalog[s].needs.indexOf(need)); flowTouched(); drawFlowSide(); }
/* After an edit, the server says what would run and what is missing. Nothing is stored. */
let checking = 0;
function flowTouched() {
  drawPalette(); drawFlowBar(); board.setDirty(true, true);
  clearTimeout(checking);
  checking = setTimeout(async () => {
    const at = JSON.stringify(currentFlow());
    try {
      const d = await postJson(`/api/flows/${encodeURIComponent(FLOW.name)}/check`, JSON.parse(at));
      if (at !== JSON.stringify(currentFlow())) return;
      Object.assign(FLOW, {status: d.status, problems: d.problems}); flowSay("");
    } catch (e) { flowSay(e.text || t("flow.failed"), true); }
    drawFlowBar(); board.setDirty(true, true);
    if (!$("#flow-side").contains(document.activeElement)) drawFlowSide();
  }, 350);
}

/* ---- toolbar and palette ---- */
function drawFlowBar() {
  const locked = !VIEW.flow.edit, busy = FLOW.run?.status === "running", dirty = flowChanged(), own = FLOW.name === FLOW.base;
  $("#flow-pick").innerHTML = FLOW.names.map(n => `<option value="${esc(n)}" ${n === FLOW.name ? "selected" : ""}>${n === FLOW.base ? t("flow.default_name") : esc(n)}</option>`).join("");
  const set = (id, off, hide = false) => { $(id).disabled = off; $(id).hidden = hide; };
  set("#flow-save", locked || own || !dirty, locked); set("#flow-saveas", locked, locked); set("#flow-delete", locked || own || (busy && FLOW.run.flow === FLOW.name), locked); set("#flow-load", false, locked);
  set("#flow-run", busy || !!FLOW.problems.length || (dirty && own), !VIEW.flow.run); set("#flow-one", busy || !!FLOW.problems.length || dirty || !chosenStage(), !VIEW.flow.run); set("#flow-stop", !busy, !VIEW.flow.run);
  $("#flow-state").innerHTML = [dirty ? `<span class="caution">${t(own ? "flow.save_as_first" : "flow.unsaved")}</span>` : "", FLOW.problems.length ? `<span class="bad">${esc(flowMessage(FLOW.problems[0]))}${FLOW.problems.length > 1 ? " " + t("flow.more", {n: FLOW.problems.length - 1}) : ""}</span>` : "",
    FLOW.run ? `<span class="${FLOW.run.status === "failed" ? "bad" : ""}">${t("flow.last", {name: FLOW.run.flow === FLOW.base ? t("flow.default_name") : esc(FLOW.run.flow), state: t("run." + FLOW.run.status)})}</span>` : ""].filter(Boolean).join("");
}
function drawPalette() {
  $("#flow-palette").innerHTML = `<h2>${t("flow.stages")}</h2>` + Object.keys(FLOW.catalog).map(s =>
    `<button class="plain" draggable="true" data-add="${s}" ${stageNode(s) ? "disabled" : ""} title="${esc(t("flow.about." + s))}">${named("stage", s)}</button>`).join("") + `<p class="dim">${t("flow.palette_hint")}</p>`;
}

/* ---- settings of the chosen stage ---- */
function settingField(f, set) {
  const v = f.key in set ? set[f.key] : f.value, id = "set-" + f.key, own = f.key in set;
  const label = `<label for="${id}">${has("set." + f.key) ? t("set." + f.key) : esc(f.key)}</label>`;
  const input = f.kind === "bool" ? `<input type="checkbox" id="${id}" data-set="${f.key}" ${v ? "checked" : ""}>`
    : f.kind === "choice" ? `<select id="${id}" data-set="${f.key}">${f.options.map(o => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
    : f.kind === "pick" ? `<div class="picks" id="${id}" data-set="${f.key}">${f.options.map(o => `<label><input type="checkbox" value="${esc(o)}" ${v.includes(o) ? "checked" : ""}> ${word(o)}</label>`).join("")}</div>`
    : `<input type="number" id="${id}" data-set="${f.key}" value="${v}" min="${f.min}" max="${f.max}" step="${f.step || 1}">`;
  const range = "min" in f ? t("flow.range", {a: num(f.min), b: num(f.max)}) : "", base = t("flow.base", {v: Array.isArray(f.value) ? f.value.map(o => word(o)).join(", ") : typeof f.value === "boolean" ? t(f.value ? "flow.on" : "flow.off") : esc(f.value)});
  return `<div class="setting ${own ? "own" : ""} kind-${f.kind}">${label}${input}<div class="dim">${[range, base].filter(Boolean).join(" · ")}${own ? ` <button class="cite" data-reset="${f.key}">${t("flow.reset")}</button>` : ""}</div></div>`;
}
function drawFlowSide() {
  const s = chosenStage(), box = $("#flow-side");
  drawFlowBar();
  if (!s) {
    box.innerHTML = `<h2>${t("flow.in_order")}</h2>` + Object.keys(FLOW.catalog).filter(stageNode).map(x => `<button class="stage-row" data-choose="${x}"><b>${named("stage", x)}</b><span style="color:var(${FLOW_COLORS[flowState(x)]})">${t("status." + flowState(x))}</span></button>`).join("") +
      (FLOW.problems.length ? `<h3>${t("flow.to_fix")}</h3>` + FLOW.problems.map(p => `<p class="bad">${esc(flowMessage(p))}</p>`).join("") : "") + `<p class="dim">${t(FLOW.name === FLOW.base ? "flow.note_default" : "flow.note_own")}</p>`;
    return;
  }
  const c = FLOW.catalog[s], n = stageNode(s), x = FLOW.status[s] || {}, live = FLOW.run?.flow === FLOW.name ? FLOW.run.stages[s] : null;
  box.innerHTML = `<h2>${named("stage", s)}</h2><p>${t("flow.about." + s)}</p>
    <dl class="facts"><dt>${t("col.status")}</dt><dd style="color:var(${FLOW_COLORS[flowState(s)]})">${t("status." + flowState(s))}</dd>
    ${x.finished_at ? `<dt>${t("col.finished")}</dt><dd>${esc(x.finished_at)}</dd>` : ""}${c.slowest ? `<dt>${t("flow.slowest")}</dt><dd>${stageTime(c.slowest)}</dd>` : ""}${(live?.counts || x.counts) ? `<dt>${t("col.contents")}</dt><dd>${flat(live?.counts || x.counts)}</dd>` : ""}</dl>
    <h3>${t("flow.settings")}</h3>${has("flow.warn." + s) ? `<p class="caution">${t("flow.warn." + s)}</p>` : ""}${c.fields.length ? `<fieldset ${VIEW.flow.edit ? "" : "disabled"}>${c.fields.map(f => settingField(f, n.settings)).join("")}</fieldset>` : `<p class="dim">${t("flow.no_settings")}</p>`}
    ${c.needs.length ? `<h3>${t("flow.inputs")}</h3>` + c.needs.map((need, i) => `<div class="need"><span>${named("stage", need)}</span>${n.getInputNode(i) ? `<span class="dim">${t("flow.linked")}</span>` : stageNode(need) ? `<button class="plain" data-link="${need}">${t("flow.link_it")}</button>` : `<span class="dim">${t("flow.uses_result")}</span>`}</div>`).join("") : ""}
    <button class="plain" data-remove="${s}">${t("flow.remove")}</button>`;
}
function changeSetting(e) {
  const box = e.target.closest("[data-set]"), s = chosenStage();
  if (!box || !s) return;
  const key = box.dataset.set, f = FLOW.catalog[s].fields.find(x => x.key === key), set = stageNode(s).settings;
  const v = f.kind === "bool" ? box.checked : f.kind === "pick" ? [...box.querySelectorAll("input:checked")].map(i => i.value) : f.kind === "choice" ? box.value : Number(box.value);
  const bad = f.kind === "pick" ? !v.length : "min" in f && (box.value === "" || v < f.min || v > f.max || (f.kind === "int" && !Number.isInteger(v)));
  if (bad) { flowSay(flowMessage({code: "flow.value", key}), true); drawFlowSide(); return; }
  flowSay("");
  if (JSON.stringify(v) === JSON.stringify(f.value)) delete set[key]; else set[key] = v;
  drawFlowSide(); flowTouched();
}

/* ---- saving, loading, running ---- */
async function openFlow(name) { const d = await getJson("/api/flows/" + encodeURIComponent(name)); showFlow(name, d); fitBoard(); store.set("flow", name); }
async function saveFlow(name) {
  if (!/^[0-9A-Za-z가-힣_-]{1,40}$/.test(name)) throw Object.assign(Error("name"), {text: t("flow.name")});
  const d = await postJson("/api/flows/" + encodeURIComponent(name), currentFlow()), chosen = chosenStage();
  if (!FLOW.names.includes(name)) FLOW.names = [FLOW.names[0], ...[...FLOW.names.slice(1), name].sort()];
  showFlow(name, d); store.set("flow", name);
  if (chosen && stageNode(chosen)) board.selectNode(stageNode(chosen));
  flowSay(t("flow.saved_as", {name}));
}
function askName(value = "") {
  const box = $("#flow-naming"), input = $("input", box);
  box.hidden = false; input.value = value; input.focus();
  return new Promise(done => {
    const end = v => { box.hidden = true; box.onsubmit = $("[data-no]", box).onclick = input.onkeydown = null; done(v); };
    box.onsubmit = e => { e.preventDefault(); end(input.value.trim()); };
    $("[data-no]", box).onclick = () => end(null);
    input.onkeydown = e => { if (e.key === "Escape") end(null); };
  });
}
async function startFlow(only) {
  if (flowChanged()) await saveFlow(FLOW.name);
  flowSay("");
  await postJson("/api/flow-runs", {name: FLOW.name, only, force: !!only});
  await watchFlow();
}
async function watchFlow() {
  clearTimeout(FLOW.timer);
  const was = FLOW.run?.status, id = FLOW.run?.id, d = await getJson("/api/flow-runs/latest?" + new URLSearchParams({run: id || "", after: FLOW.seen}));
  const log = $("#flow-log"), low = log.scrollTop + log.clientHeight > log.scrollHeight - 30;
  if (d.run?.id !== id || !d.run) log.textContent = "";
  if (d.log) {
    const lines = (log.textContent + d.log).split("\n"), most = VIEW.flow.log_lines;
    log.textContent = lines.slice(-most).join("\n");
    if (low || d.run?.id !== id) log.scrollTop = log.scrollHeight;
  }
  log.dataset.empty = d.run ? "" : t("flow.no_log");
  const before = JSON.stringify(FLOW.run?.stages);
  Object.assign(FLOW, {run: d.run, seen: d.next});
  const ended = was === "running" && d.run?.status !== "running";
  if (ended && d.run.flow === FLOW.name) {
    const x = await postJson(`/api/flows/${encodeURIComponent(FLOW.name)}/check`, currentFlow());
    Object.assign(FLOW, {status: x.status, problems: x.problems});
  }
  if (ended) flowSay(d.run.error || "", d.run.status === "failed");
  board.setDirty(true, true);
  if (ended || JSON.stringify(d.run?.stages) !== before) { if ($("#flow-side").contains(document.activeElement)) drawFlowBar(); else drawFlowSide(); }
  if (d.run?.status === "running") FLOW.timer = setTimeout(() => watchFlow().catch(() => FLOW.timer = setTimeout(watchFlow, 5000)), VIEW.flow.poll_ms);
}
async function loadFlows() {
  if (board) { paintBoard(); drawFlowBar(); drawPalette(); drawFlowSide(); fitBoard(); return watchFlow(); }
  const d = await getJson("/api/flows");
  Object.assign(FLOW, {catalog: Object.fromEntries(d.catalog.map(c => [c.stage, c])), names: d.flows, base: d.default});
  makeBoard(); wireFlow();
  const last = store.get("flow");
  await openFlow(d.flows.includes(last) ? last : d.default);
  await watchFlow();
}
function wireFlow() {
  const on = (id, f) => $(id).onclick = async () => { try { await f(); } catch (e) { console.warn(e); flowSay(e.text || t("flow.failed"), true); } };
  $("#flow-pick").onchange = async e => { try { await openFlow(e.target.value); flowSay(""); } catch { flowSay(t("flow.failed"), true); } };
  on("#flow-save", () => saveFlow(FLOW.name));
  on("#flow-saveas", async () => { const n = await askName(FLOW.name === FLOW.base ? "" : FLOW.name); if (n) await saveFlow(n); });
  on("#flow-run", () => startFlow());
  on("#flow-one", () => startFlow([chosenStage()]));
  on("#flow-stop", async () => { await postJson("/api/flow-runs/stop"); flowSay(t("flow.stopping")); });
  on("#flow-fit", fitBoard);
  /* Deleting takes the results with it, so the button asks once more. */
  on("#flow-delete", async () => {
    const b = $("#flow-delete");
    if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = t("flow.delete_sure"); setTimeout(() => { delete b.dataset.sure; b.textContent = t("flow.delete"); }, 4000); return; }
    const name = FLOW.name;
    await postJson(`/api/flows/${encodeURIComponent(name)}/delete`);
    FLOW.names = FLOW.names.filter(n => n !== name);
    await openFlow(FLOW.base); flowSay(t("flow.deleted", {name}));
  });
  on("#flow-export", () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(currentFlow(), null, 1)], {type: "application/json"})); a.download = `flow-${FLOW.name}.json`;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  on("#flow-load", () => $("#flow-file").click());
  $("#flow-file").onchange = async e => {
    const file = e.target.files[0]; e.target.value = "";
    if (!file) return;
    try {
      const flow = JSON.parse(await file.text()), name = FLOW.name, saved = FLOW.saved;
      showFlow(name, await postJson(`/api/flows/${encodeURIComponent(name)}/check`, flow));
      FLOW.saved = saved; drawFlowBar(); fitBoard(); flowSay(t("flow.loaded", {name: file.name}));
    } catch (x) { flowSay(x.text || t("flow.format"), true); }
  };
  $("#flow-palette").onclick = e => { const s = e.target.dataset.add; if (s) addStage(s); };
  $("#flow-palette").ondragstart = e => e.dataTransfer.setData("text/stage", e.target.dataset.add);
  $("#flow-side").onchange = changeSetting;
  $("#flow-side").onclick = e => {
    const d = e.target.closest("button")?.dataset, s = chosenStage();
    if (!d) return;
    if (d.choose) { board.selectNode(stageNode(d.choose)); drawFlowSide(); }
    if (d.link) linkNeed(s, d.link);
    if (d.remove) { board.deselectAllNodes(); sheet.remove(stageNode(d.remove)); drawFlowSide(); }
    if (d.reset) { delete stageNode(s).settings[d.reset]; drawFlowSide(); flowTouched(); }
  };
}
