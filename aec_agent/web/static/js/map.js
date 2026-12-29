"use strict";
/* Node-link view of the graph. Type is shown by shape as well as colour. */
const SVG = "http://www.w3.org/2000/svg";
const shape = label => {
  const {shape: kind = "circle", size: r = 9} = VIEW.map.nodes[label] || {};
  return {r, d: {square: `M${-r} ${-r}H${r}V${r}H${-r}Z`, circle: `M${-r} 0a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`,
    diamond: `M0 ${-r * 1.3}L${r * 1.3} 0L0 ${r * 1.3}L${-r * 1.3} 0Z`, triangle: `M0 ${-r * 1.2}L${r * 1.15} ${r * .9}H${-r * 1.15}Z`}[kind]};
};
const shortName = n => n.count !== undefined ? `${word(n.label)} ${num(n.count)}` : cut(n.label === "Clause" ? [n.no, n.title].filter(Boolean).join(" ") || cut(n.doc_title || "", 14) : nodeName(n), 18);

class GraphView {
  constructor(svg, {onSelect, onOpen, spread = 1, showRelations = false}) {
    Object.assign(this, {svg, onSelect, onOpen, spread, showRelations, nodes: new Map(), edges: new Map(), view: {x: 0, y: 0, k: 1}, heat: 0, chosen: null, lit: null, ticks: 0});
    svg.innerHTML = `<defs><marker id="head" viewBox="0 0 8 8" refX="7.5" refY="4" markerUnits="userSpaceOnUse" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0L8 4L0 8z"/></marker></defs><g><g class="es"></g><g class="ns"></g></g>`;
    this.root = svg.children[1]; [this.es, this.ns] = this.root.children;
    this.listen();
  }
  /* Merge new data in; nodes already drawn stay where they are. */
  add(data, around) {
    const seed = this.nodes.get(around), fresh = data.nodes.filter(n => !this.nodes.has(n.id));
    data.nodes.forEach(n => { const old = this.nodes.get(n.id); if (old && n.hidden !== undefined) old.data.hidden = n.hidden; });
    fresh.forEach((n, i) => {
      const a = i * 2.4, d = 30 * Math.sqrt(i + 1), g = document.createElementNS(SVG, "g"), s = shape(n.label);
      g.setAttribute("class", `gn t-${n.label}`); g.setAttribute("tabindex", 0); g.setAttribute("role", "button");
      g.innerHTML = `<title></title><circle class="hit-area" r="${s.r + 8}"/><path d="${s.d}"/><text y="${s.r + 13}"></text><text class="plus" x="${s.r + 2}" y="${-s.r + 1}"></text>`;
      this.ns.append(g);
      const node = {id: n.id, data: n, g, r: s.r, x: (seed?.x || 0) + d * Math.cos(a), y: (seed?.y || 0) + d * Math.sin(a), vx: 0, vy: 0};
      g.node = node; this.nodes.set(n.id, node);
    });
    for (const e of data.edges) {
      const key = [e.src, e.rel, e.dst].join("\n"), a = this.nodes.get(e.src), b = this.nodes.get(e.dst);
      if (this.edges.has(key) || !a || !b) continue;
      const g = document.createElementNS(SVG, "g");
      g.setAttribute("class", "ge"); g.innerHTML = `<path marker-end="url(#head)"/><text></text>`;
      this.es.append(g); this.edges.set(key, {a, b, rel: e.rel, count: e.count, g});
    }
    const pairs = {};
    for (const e of this.edges.values()) (pairs[[e.a.id, e.b.id].sort().join("\n")] ??= []).push(e);
    Object.values(pairs).forEach(list => list.forEach((e, i) => e.bend = list.length > 1 ? (i - (list.length - 1) / 2) * 44 * (e.a.id < e.b.id ? 1 : -1) : 0));
    for (const n of this.nodes.values()) n.links = 0;
    for (const e of this.edges.values()) { e.a.links++; e.b.links++; }
    this.room = this.spread * (1 + Math.min(1.2, this.nodes.size / 110));
    this.label(); this.start();
  }
  label() {
    for (const {g, data: n} of this.nodes.values()) {
      const [title, , , text, plus] = g.children;
      title.textContent = n.count === undefined ? `${word(n.label)} · ${nodeName(n)}${n.hidden ? "\n" + t("map.hidden", {n: num(n.hidden)}) : ""}` : shortName(n);
      text.textContent = shortName(n); plus.textContent = n.hidden ? "+" + num(n.hidden) : "";
      g.setAttribute("aria-label", title.textContent);
    }
    for (const e of this.edges.values()) e.g.lastChild.textContent = word(e.rel) + (e.count === undefined ? "" : " " + num(e.count));
  }
  start() {
    this.heat = 1;
    if (matchMedia("(prefers-reduced-motion:reduce)").matches) { while (this.heat > .01) this.step(); this.fit(); return; }
    for (let i = 0; i < 60; i++) this.step();              // skip the tangled beginning
    this.fit();
    if (!this.running) { this.running = true; requestAnimationFrame(() => this.frame()); }
  }
  frame() {
    if (!this.svg.isConnected) return this.running = false;
    this.step(); this.draw();
    if (this.auto) this.fit();
    if (this.heat > .01) requestAnimationFrame(() => this.frame()); else { this.running = false; this.declutter(); }
    if (!(this.ticks = (this.ticks + 1) % 12 || 0)) this.declutter();
  }
  step() {
    const ns = [...this.nodes.values()], h = this.heat, gap = 5200 * this.room;
    for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++) {
      const a = ns[i], b = ns[j], dx = a.x - b.x || .1, dy = a.y - b.y || .1, d2 = dx * dx + dy * dy + 60;
      if (d2 > 490000) continue;
      const f = gap / d2 * h / Math.sqrt(d2), near = Math.max(0, 44 - Math.sqrt(d2)) * .02;
      a.vx += dx * (f + near); a.vy += dy * (f + near); b.vx -= dx * (f + near); b.vy -= dy * (f + near);
    }
    for (const {a, b} of this.edges.values()) {
      if (a === b) continue;
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, want = (70 + 6 * Math.min(12, Math.min(a.links, b.links))) * this.room;
      const f = (d - want) / d * .12 * h, w = a.links / (a.links + b.links);
      a.vx += dx * f * (1 - w) * 2; a.vy += dy * f * (1 - w) * 2; b.vx -= dx * f * w * 2; b.vy -= dy * f * w * 2;
    }
    for (const n of ns) {
      n.vx -= n.x * .004 * h; n.vy -= n.y * .006 * h;
      if (n === this.held) { n.vx = n.vy = 0; continue; }
      const v = Math.hypot(n.vx, n.vy), s = v > 30 ? 30 / v : 1;
      n.x += n.vx *= .62 * s; n.y += n.vy *= .62 * s;
    }
    this.heat *= this.held ? 1 : .984;
  }
  draw() {
    for (const {g, x, y} of this.nodes.values()) g.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
    for (const {a, b, bend, g} of this.edges.values()) {
      const [path, text] = g.children;
      let mx, my;
      if (a === b) {
        path.setAttribute("d", `M${a.x - 7} ${a.y - a.r - 1}c-34 -52 48 -52 ${14} 0`); mx = a.x; my = a.y - a.r - 44;
      } else {
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, cx = (a.x + b.x) / 2 - dy / d * bend, cy = (a.y + b.y) / 2 + dx / d * bend;
        const trim = (n, r) => { const ex = cx - n.x, ey = cy - n.y, l = Math.hypot(ex, ey) || 1; return [n.x + ex / l * r, n.y + ey / l * r]; };
        const [x1, y1] = trim(a, a.r + 1), [x2, y2] = trim(b, b.r + 4);
        path.setAttribute("d", `M${x1.toFixed(1)} ${y1.toFixed(1)}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`);
        mx = (a.x + b.x) / 4 + cx / 2; my = (a.y + b.y) / 4 + cy / 2;
      }
      text.setAttribute("x", mx.toFixed(1)); text.setAttribute("y", (my - 3).toFixed(1));
    }
  }
  place() { const {x, y, k} = this.view; this.root.setAttribute("transform", `translate(${x} ${y}) scale(${k})`); this.svg.classList.toggle("far", k < .62); }
  fit() {
    const ns = [...this.nodes.values()], {clientWidth: w, clientHeight: h} = this.svg;
    if (!ns.length || !w) return;
    const xs = ns.map(n => n.x), ys = ns.map(n => n.y), x0 = Math.min(...xs) - 70, x1 = Math.max(...xs) + 70, y0 = Math.min(...ys) - 50, y1 = Math.max(...ys) + 40;
    const k = Math.min(1.5, w / (x1 - x0), h / (y1 - y0));
    this.view = {k, x: w / 2 - k * (x0 + x1) / 2, y: h / 2 - k * (y0 + y1) / 2}; this.auto = true;
    this.draw(); this.place();
  }
  zoom(f, x = this.svg.clientWidth / 2, y = this.svg.clientHeight / 2) {
    const v = this.view, k = Math.min(4, Math.max(.12, v.k * f));
    this.auto = false; this.view = {k, x: x - (x - v.x) * k / v.k, y: y - (y - v.y) * k / v.k}; this.place();
  }
  /* Names that would sit on another name are left out; lit nodes, then well-connected ones, come first. */
  declutter() {
    const taken = [], rank = n => (n === this.chosen ? 4000 : 0) + (n.g.classList.contains("origin") ? 3000 : 0) + (n.g.classList.contains("near") ? 1000 : 0) + n.links;
    for (const n of [...this.nodes.values()].sort((a, b) => rank(b) - rank(a))) {
      const s = n.g.children[3].textContent, w = [...s].reduce((x, c) => x + (c > "\u1100" ? 11 : 6.2), 0) / 2 + 2, y = n.y + n.r + 13;
      const hidden = taken.some(b => Math.abs(b.x - n.x) < b.w + w && Math.abs(b.y - y) < 13);
      n.g.classList.toggle("mute", hidden);
      if (!hidden) taken.push({x: n.x, y, w});
    }
  }
  /* Light up one node, its relations and what they reach. */
  focus(n) {
    const near = new Set(n ? [n] : []), named = new Set();
    if (n === this.focused && n) return;
    this.focused = n;
    for (const e of this.edges.values()) {
      const on = n && (e.a === n || e.b === n);
      e.g.classList.toggle("on", !!on); if (on) { near.add(e.a); near.add(e.b); }
      const kind = e.rel + (e.a === n);                 // name each relation once, not on every line
      e.g.classList.toggle("named", !!on && !named.has(kind)); if (on) named.add(kind);
    }
    this.svg.classList.toggle("dimmed", !!n);
    for (const x of this.nodes.values()) { x.g.classList.toggle("near", near.has(x)); x.g.classList.toggle("chosen", x === this.chosen); }
    this.declutter();
  }
  /* `quiet` shows the node without dimming the rest. */
  select(n, quiet) { this.chosen = n; this.lit = quiet ? null : n; this.focused = undefined; this.focus(this.lit); this.onSelect?.(n); }
  listen() {
    const {svg} = this, at = e => e.target.closest?.(".gn")?.node, touches = new Map();
    let grab = null, moved = 0, last = null;
    svg.addEventListener("wheel", e => { e.preventDefault(); const r = svg.getBoundingClientRect(); this.zoom(Math.exp(-e.deltaY * .0015), e.clientX - r.left, e.clientY - r.top); }, {passive: false});
    svg.addEventListener("pointerdown", e => {
      if (e.button) return;
      touches.set(e.pointerId, e); svg.setPointerCapture(e.pointerId);
      grab = touches.size > 1 ? null : {n: at(e), x: e.clientX, y: e.clientY}; moved = 0;
    });
    svg.addEventListener("pointermove", e => {
      if (touches.size === 2 && touches.has(e.pointerId)) {        // pinch
        const other = [...touches.values()].find(p => p.pointerId !== e.pointerId), old = touches.get(e.pointerId), r = svg.getBoundingClientRect();
        const gap = p => Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY);
        this.zoom(gap(e) / (gap(old) || 1), (e.clientX + other.clientX) / 2 - r.left, (e.clientY + other.clientY) / 2 - r.top);
        touches.set(e.pointerId, e); moved = 99; return;
      }
      if (!grab) { if (!touches.size) this.focus(at(e) || this.lit); return; }
      const dx = e.clientX - grab.x, dy = e.clientY - grab.y;
      moved += Math.abs(dx) + Math.abs(dy); grab.x = e.clientX; grab.y = e.clientY;
      if (moved < 4) return;
      this.auto = false;
      if (grab.n) {
        this.held = grab.n; grab.n.x += dx / this.view.k; grab.n.y += dy / this.view.k; this.heat = Math.max(this.heat, .25);
        if (!this.running) { this.running = true; requestAnimationFrame(() => this.frame()); }
      } else { this.view.x += dx; this.view.y += dy; this.place(); }
    });
    const end = e => {
      const n = grab?.n;
      if (e.type === "pointerup" && grab && moved < 4) {
        const twice = last && last.n === n && e.timeStamp - last.time < 350;
        last = twice ? null : {n, time: e.timeStamp};
        twice && n ? this.onOpen?.(n) : this.select(n || null);
      }
      touches.delete(e.pointerId); grab = null; this.held = null;
    };
    svg.addEventListener("pointerup", end); svg.addEventListener("pointercancel", end);
    svg.addEventListener("pointerleave", () => this.focus(this.lit));
    svg.addEventListener("keydown", e => {
      const n = at(e);
      if (n && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.key === "Enter" && this.chosen === n ? this.onOpen?.(n) : this.select(n); }
      else if (e.key === "+" || e.key === "=") this.zoom(1.25); else if (e.key === "-") this.zoom(.8);
    });
  }
}

const mapPrefs = {per: VIEW.map.neighbours, off: new Set()};       // kept while the page is open
let mapTurn = 0;
async function drawMap(id, hopText) {
  const box = $("#data"), hops = Math.min(VIEW.map.max_hops, Math.max(1, +hopText || VIEW.map.hops)), turn = ++mapTurn;
  const [stats, first] = await Promise.all([getJson("/api/data").then(d => d.graph), id ? null : getJson("/api/graph/schema")]);
  if (turn !== mapTurn) return;
  const legend = Object.keys(stats.nodes).map(l => `<span class="key-item"><svg viewBox="-18 -18 36 36" class="t-${esc(l)}"><path d="${shape(l).d}"/></svg>${word(l)}</span>`).join("");
  box.innerHTML = `<a class="back" href="${route("data", "graph")}">← ${t("purpose.graph")}</a>
    <div class="mapbar"><form class="pick"><input aria-label="${t("map.find")}" placeholder="${t("map.find")}" autocomplete="off"><div class="found" hidden></div></form>
      ${id ? `<span class="seg" role="group" aria-label="${t("map.hops")}"><b>${t("map.hops")}</b>${Array.from({length: VIEW.map.max_hops}, (_, i) => i + 1).map(h => `<a class="chip${h === hops ? " on" : ""}" ${h === hops ? 'aria-current="true"' : ""} href="${route("data", "graph", "map", id, h)}">${h}</a>`).join("")}</span>
      <label class="seg"><b>${t("map.per")}</b><select>${VIEW.map.neighbour_options.map(n => `<option${n === mapPrefs.per ? " selected" : ""}>${n}</option>`).join("")}</select></label>
      <a class="chip" href="${route("data", "graph", "map")}">${t("map.ontology")}</a>` : ""}<button class="plain" data-fit>${t("map.fit")}</button></div>
    ${id ? `<div class="chips rels">${Object.keys(stats.edges).map(r => `<label class="chip"><input type="checkbox" value="${esc(r)}" ${mapPrefs.off.has(r) ? "" : "checked"}>${word(r)}</label>`).join("")}</div>` : ""}
    <div class="mapbox"><svg class="net" role="group" aria-label="${t("purpose.graph")}"></svg><div class="legend">${legend}</div><aside class="info dim">${t(id ? "map.pick" : "map.schema")}</aside></div>
    <p class="dim"><span class="count"></span> ${t("map.help")}</p>`;
  const svg = $(".net", box), info = $(".info", box), count = $(".count", box);
  const wanted = () => Object.keys(stats.edges).filter(r => !mapPrefs.off.has(r));
  const load = (from, h) => wanted().length ? getJson("/api/graph/network?" + new URLSearchParams({id: from, hops: h, per: mapPrefs.per, rels: wanted().join(",")})) : null;
  let expanding = {};
  const expand = async n => {
    const per = expanding[n.id] = Math.min(VIEW.map.max_neighbours, (expanding[n.id] || mapPrefs.per) * 2);
    const d = await getJson("/api/graph/network?" + new URLSearchParams({id: n.id, hops: 1, per, rels: wanted().join(",")}));
    const center = d.nodes.find(x => x.id === n.id), before = view.nodes.size;
    view.add({nodes: d.nodes.map(x => x === center ? x : {...x, hidden: undefined}), edges: d.edges}, n.id);
    tally(); view.select(n);
    if (view.nodes.size === before) $(".more", info)?.replaceChildren(center.hidden ? t("map.hidden", {n: num(center.hidden)}) : t("map.full"));
  };
  const describe = async n => {
    if (!n) { info.className = "info dim"; info.textContent = t(id ? "map.pick" : "map.schema"); return; }
    if (!id) return location.hash = route("data", "graph", "nodes", n.id);
    info.className = "info";
    info.innerHTML = `<div class="dim">${word(n.data.label)}</div><h3>${esc(nodeName(n.data))}</h3><div class="acts"><button class="plain" data-expand>${t("map.expand")}</button>
      <a class="chip" href="${route("data", "graph", "map", n.id, hops)}">${t("map.center")}</a><a class="chip" href="${route("data", "graph", "node", n.id)}">${t("map.detail")}</a></div>
      <div class="more dim">${n.data.hidden ? t("map.hidden", {n: num(n.data.hidden)}) : ""}</div><div class="text"></div>`;
    $("[data-expand]", info).onclick = () => expand(n);
    try {
      const d = await getJson("/api/graph/node?" + new URLSearchParams({id: n.id}));
      if (view.chosen !== n) return;
      $(".text", info).innerHTML = `<div class="chips">${d.links.map(l => `<span class="chip off">${l.out ? "→" : "←"} ${word(l.rel)} <span>${num(l.total)}</span></span>`).join("")}</div>
        <div class="rich">${rich(d.passage || nodeNote(d.node))}</div>${linkRow(d.source)}`;
    } catch { /* the name above is enough */ }
  };
  const view = new GraphView(svg, {onSelect: describe, onOpen: n => id ? expand(n) : describe(n), spread: id ? 1 : 2.1});
  svg.classList.toggle("schema", !id);
  const tally = cut => count.textContent = t("map.count", {n: num(view.nodes.size), e: num(view.edges.size)}) + ". " + (cut ? t("map.cut", {n: num(view.nodes.size)}) : "");
  if (id) {
    const d = await load(id, hops) || {nodes: [(await getJson("/api/graph/node?" + new URLSearchParams({id}))).node], edges: []};
    if (turn !== mapTurn) return;
    view.add(d); tally(d.cut); view.nodes.get(id).g.classList.add("origin"); view.select(view.nodes.get(id), true);
  } else { view.add(first); tally(); }
  $("[data-fit]", box).onclick = () => view.fit();
  new ResizeObserver(() => { if (view.auto) view.fit(); }).observe(svg);
  if (id) {
    $("select", box).onchange = e => { mapPrefs.per = +e.target.value; drawMap(id, hops); };
    $(".rels", box).onchange = e => { mapPrefs.off[e.target.checked ? "delete" : "add"](e.target.value); drawMap(id, hops); };
  }
  /* pick a starting node */
  const input = $(".pick input", box), list = $(".found", box);
  let typing;
  const search = async () => {
    const q = input.value.trim();
    if (!q) return list.hidden = true;
    const got = await Promise.all(VIEW.map.start_types.filter(l => l in stats.nodes).map(label => getJson("/api/graph/nodes?" + new URLSearchParams({label, q, limit: VIEW.map.start_results}))));
    if (q !== input.value.trim()) return;
    const nodes = got.flatMap(g => g.nodes);
    list.hidden = false;
    list.innerHTML = nodes.map(n => `<a href="${route("data", "graph", "map", n.id, hops)}"><span class="dim">${word(n.label)}</span> ${esc(nodeName(n))}</a>`).join("") || `<p class="dim">${t("map.none")}</p>`;
  };
  input.oninput = () => { clearTimeout(typing); typing = setTimeout(search, 200); };
  input.onkeydown = e => { if (e.key === "Escape") list.hidden = true; };
  $(".pick", box).onsubmit = e => { e.preventDefault(); const a = $("a", list); if (!list.hidden && a) location.hash = a.hash; else search(); };
  $(".pick", box).addEventListener("focusout", e => { if (!$(".pick", box).contains(e.relatedTarget)) setTimeout(() => list.hidden = true, 150); });
}
