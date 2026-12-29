"use strict";
/* Pipeline state, and datasets record by record. */
const chip = (href, label, n) => `<a class="chip" href="${href}">${label} <span>${num(n)}</span></a>`;
/* Counts of a dataset. Each opens its file; a count with no file behind it is plain text. */
const partLinks = (kind, counts) => `<div class="chips">${Object.entries(counts).map(([k, n]) => {
  const file = (VIEW.datasets.count_files[kind] || {})[k];
  return file === null ? `<span class="chip off">${word(k)} <span>${num(n)}</span></span>` : chip(route("data", kind, file || k), word(k), n);
}).join("")}</div>`;
const graphLinks = (kind, counts) => `<div class="chips">${Object.entries(counts).map(([k, n]) => chip(route("data", "graph", kind, k), word(k), n)).join("")}</div>`;
const loadData = page("#data", "/api/data", d => {
  const docs = d.documents;
  return `<h2>${t("data.pipeline")}</h2>` + table([["col.stage", "s"], ["col.status", "s"], ["col.result"], ["col.finished", "n"]], d.stages.map(s => [named("stage", s.stage), named("status", s.status), flat(s.counts), esc(s.finished_at || "-")])) +
    `<h2>${t("data.datasets")}</h2><p class="dim">${t("data.click")}</p>` + table([["col.purpose", "s"], ["col.contents"], ["col.location", "s"]], Object.entries(d.datasets).map(([k, v]) => [`<a href="${route("data", k)}">${named("purpose", k)}</a>`, partLinks(k, v), `${esc(d.datasets_folder)}/${esc(k)}`])) +
    `<h2>${t("data.graph")} <a class="chip" href="${route("data", "graph", "map")}">${t("map.open")}</a></h2>` + table([["col.kind", "s"], ["col.count"]], [[t("word.nodes"), graphLinks("nodes", d.graph.nodes)], [t("word.edges"), graphLinks("edges", d.graph.edges)]]) +
    `<h2>${t("data.documents", {n: num(docs.length)})}</h2>` + table([["col.document"], ["col.origin", "s"], ["col.published", "s"], ["col.status"], ["col.chunks", "n"]], docs.map(x => [`<a href="/document?id=${encodeURIComponent(x.doc_id)}" target="_blank">${esc(x.title)}</a>` + (x.caution ? `<div class="caution">${esc(tr(x.caution))}</div>` : ""),
      named("origin", x.origin), esc(x.published), x.current ? t("doc.current") : t("doc.superseded", {c: esc(x.superseded_by)}), num(x.chunks)]));
});

function fieldBox(f) {
  const label = has("field." + f.label) ? t("field." + f.label) : esc(f.label), text = show(f.text);
  const body = f.look === "data" ? `<pre>${esc(text)}</pre>` : `<div class="rich">${rich(text)}</div>`;
  return f.look === "long" ? `<details class="field long"><summary>${label} <span class="dim">${t("chars", {n: num(text.length)})}</span></summary>${body}</details>`
    : `<div class="field look-${f.look}"><b>${label}</b>${body}</div>`;
}
function recordCard(r) {
  const v = r.vector;
  return `<details class="rec"><summary><span class="no">${num(r.n)}</span><span class="head">${esc(r.head)}</span>${r.score === undefined ? "" : `<span class="score" title="${t("vector.score")}">${r.score.toFixed(3)}</span>`}
      <span class="sub">${esc([r.doc, ...r.tags].filter(Boolean).join(" · "))}</span></summary>
    ${r.fields.map(fieldBox).join("")}
    ${v ? `<div class="field"><b>${t("vector.values")}</b><div class="dim">${t("vector.info", {d: num(v.dimension), l: v.length})}</div><code>[${v.first.join(", ")}, …]</code></div>
      <button class="plain" data-near="${r.n}">${t("vector.near")}</button>` : ""}${linkRow(r.links)}</details>`;
}

/* datasets */
async function drawDataset(kind, part) {
  const box = $("#data"), all = await getJson("/api/datasets"), set = all.find(d => d.kind === kind);
  if (!set) return location.hash = route("data");
  part = part || set.parts.find(p => p.name === VIEW.datasets.first_file[kind])?.name || set.parts[0]?.name;
  const vector = kind === "vector";
  box.innerHTML = `${back("data", "tab.data")}<h2>${named("purpose", kind)}</h2>
    <div class="chips">${set.parts.map(p => `<a class="chip${p.name === part ? " on" : ""}" href="${route("data", kind, p.name)}">${word(p.name)} <span>${num(p.rows)}</span></a>`).join("")}</div>
    ${has("explain." + kind) ? `<p class="dim">${t("explain." + kind)}</p>` : ""}
    <form class="finder"><input aria-label="${t("find")}" placeholder="${t(vector ? "vector.hint" : "data.hint")}">
      ${vector ? `<select aria-label="${t("find")}"><option value="near">${t("vector.meaning")}</option><option value="text">${t("vector.words")}</option></select>` : ""}<button>${t("find")}</button></form>
    <div class="list"></div>`;
  const form = $(".finder", box), list = $(".list", box);
  let turn = 0;
  const draw = async (offset = 0, row = null) => {
    const q = $("input", form).value.trim(), near = row || (vector && q && $("select", form).value === "near"), mine = ++turn;
    list.innerHTML = `<p class="dim">${t("loading")}</p>`;
    try {
      const d = await getJson(near ? `/api/vectors/nearest?${new URLSearchParams(row ? {row} : {q})}`
        : `/api/datasets/${encodeURIComponent(kind)}/${encodeURIComponent(part)}?${new URLSearchParams({q, offset, limit: VIEW.limits.page_size})}`);
      if (mine !== turn) return;
      list.innerHTML = `<p class="dim">${near ? t(row ? "vector.nearRow" : "vector.nearText", {n: row || "", c: num(d.total)}) : t("found", {n: num(d.total)})}</p>` + d.rows.map(recordCard).join("") + (near ? "" : pager(d.total, offset));
    } catch { if (mine === turn) list.textContent = t("find.failed"); }
  };
  form.onsubmit = e => { e.preventDefault(); draw(); };
  list.onclick = e => {
    const b = e.target.closest("[data-go],[data-near]");
    if (b) { draw(+b.dataset.go || 0, b.dataset.near || null); box.closest(".page").scrollTop = 0; }
  };
  draw();
}
