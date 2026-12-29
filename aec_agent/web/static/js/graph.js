"use strict";
/* The graph as lists, and one node with its neighbours. */
const nodeName = n => ({Clause: () => [n.doc_title, n.no, n.title].filter(Boolean).join(" "), Limit: () => `${n.value}${n.unit} ${n.qualifier}`}[n.label] || (() => n.title))();
const nodeNote = n => n.sentence || n.condition || (n.label === "Norm" && !n.in_corpus ? t("graph.absent") : n.published) || "";
const nodeLink = n => `<a href="${route("data", "graph", "node", n.id)}">${esc(nodeName(n))}</a>`;
async function drawGraphList(kind, name) {
  const box = $("#data"), stats = (await getJson("/api/data")).graph;
  kind = kind || "nodes"; name = name || VIEW.map.start_types[0];
  const chips = (k, o) => Object.entries(o).map(([n, c]) => `<a class="chip${k === kind && n === name ? " on" : ""}" href="${route("data", "graph", k, n)}">${word(n)} <span>${num(c)}</span></a>`).join("");
  box.innerHTML = `${back("data", "tab.data")}<h2>${t("purpose.graph")} <a class="chip" href="${route("data", "graph", "map")}">${t("map.open")}</a></h2><p class="dim">${t("explain.graph")}</p>
    <div class="chips"><b>${t("word.nodes")}</b>${chips("nodes", stats.nodes)}</div><div class="chips"><b>${t("word.edges")}</b>${chips("edges", stats.edges)}</div>
    <form class="finder"><input aria-label="${t("find")}" placeholder="${t("graph.hint")}"><button>${t("find")}</button></form><div class="list"></div>`;
  const form = $(".finder", box), list = $(".list", box);
  const draw = async (offset = 0) => {
    const q = $("input", form).value.trim();
    try {
      const d = await getJson(kind === "nodes" ? `/api/graph/nodes?${new URLSearchParams({label: name, q, offset, limit: VIEW.limits.page_size})}` : `/api/graph/relations?${new URLSearchParams({rel: name, q, offset, limit: VIEW.limits.page_size})}`);
      list.innerHTML = `<p class="dim">${t("found", {n: num(d.total)})}</p>` + (kind === "nodes"
        ? table([["col.name"], ["col.contents"]], d.nodes.map(n => [nodeLink(n), esc(nodeNote(n))]))
        : table([["col.from"], ["col.relation", "s"], ["col.to"]], d.edges.map(e => [nodeLink(e.src), `→ ${word(name)}`, nodeLink(e.dst) + `<div class="dim">${esc(nodeNote(e.dst))}</div>`]))) + pager(d.total, offset);
    } catch { list.textContent = t("find.failed"); }
  };
  form.onsubmit = e => { e.preventDefault(); draw(); };
  list.onclick = e => { const b = e.target.closest("[data-go]"); if (b) { draw(+b.dataset.go); box.closest(".page").scrollTop = 0; } };
  draw();
}
/* The node in the middle, what points to it on the left, what it points to on the right. */
function nodeMap(d) {
  const side = out => d.links.filter(l => l.out === out).flatMap(l => l.nodes.slice(0, 6).map(n => ({n, rel: l.rel})));
  const L = side(false).slice(0, 12), R = side(true).slice(0, 12), h = Math.max(L.length, R.length, 2) * 46 + 16, W = 960, mid = h / 2;
  const box = (n, x, y, w, main) => `<a href="${route("data", "graph", "node", n.id)}"><g class="node${main ? " main" : ""}"><title>${esc(nodeName(n))}</title><rect x="${x}" y="${y - 18}" width="${w}" height="36" rx="7"/>
    <text x="${x + 10}" y="${y - 3}">${esc(cut(n.label === "Clause" ? [n.no, n.title].filter(Boolean).join(" ") || nodeName(n) : nodeName(n), 21))}</text>
    <text x="${x + 10}" y="${y + 11}" class="kind">${esc(cut(word(n.label) + (n.label === "Clause" ? " · " + (n.doc_title || "") : ""), 24))}</text></g></a>`;
  const ys = a => a.map((_, i) => (i + .5) * h / a.length);
  const edges = (a, left) => ys(a).map((y, i) => {
    const x1 = left ? 270 : 610, x2 = left ? 350 : 690, [ya, yb] = left ? [y, mid] : [mid, y];
    return `<path d="M${x1} ${ya}C${x1 + 40} ${ya} ${x2 - 40} ${yb} ${x2 - 2} ${yb}" marker-end="url(#tip)"/>`;
  }).join("");
  const tags = (a, left) => ys(a).map((y, i) => i && a[i - 1].rel === a[i].rel ? "" : `<text class="kind" x="${left ? 276 : 684}" y="${y - 5}" text-anchor="${left ? "start" : "end"}">${word(a[i].rel)}</text>`).join("");
  return `<div class="box scroll map"><svg viewBox="0 0 ${W} ${h}" role="img" aria-label="${t("graph.label")}"><defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
    ${edges(L, true)}${edges(R, false)}${tags(L, true)}${tags(R, false)}${L.map((x, i) => box(x.n, 10, ys(L)[i], 260)).join("")}${box(d.node, 350, mid, 260, true)}${R.map((x, i) => box(x.n, 690, ys(R)[i], 260)).join("")}</svg></div>`;
}
async function drawNode(id) {
  const box = $("#data"), d = await getJson("/api/graph/node?" + new URLSearchParams({id})), n = d.node;
  const facts = Object.entries(n).filter(([k, v]) => !["id", "chunks", "label", "url", "title"].includes(k) && v !== "" && v !== null);
  box.innerHTML = `<a class="back" href="${route("data", "graph", "nodes", n.label)}">← ${word(n.label)}</a><h2>${esc(nodeName(n))} <a class="chip" href="${route("data", "graph", "map", id)}">${t("map.here")}</a></h2>${nodeMap(d)}
    <dl class="facts">${facts.map(([k, v]) => `<dt>${has("prop." + k) ? t("prop." + k) : esc(k)}</dt><dd>${esc(v === true ? t("yes") : v === false ? t("no") : show(v))}</dd>`).join("")}</dl>
    ${d.passage ? `<h2>${t("field.text")}</h2><div class="box read rich">${rich(d.passage)}</div>${linkRow(d.source)}` : ""}
    ${d.links.map(l => `<h2>${l.out ? "→" : "←"} ${word(l.rel)} <span class="dim">${t(l.out ? "graph.out" : "graph.in", {n: num(l.total)})}</span></h2>` +
      table([["col.name"], ["col.contents"]], l.nodes.map(x => [nodeLink(x), esc(nodeNote(x))])) + (l.total > l.nodes.length ? `<p class="dim">${t("graph.more", {n: num(l.total - l.nodes.length)})}</p>` : "")).join("")}`;
}
