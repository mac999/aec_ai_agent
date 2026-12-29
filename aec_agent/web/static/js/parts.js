"use strict";
/* Pieces of markup more than one page uses. */
const show = v => typeof v === "string" ? v : JSON.stringify(v, null, 1);
/* Lines written as "a | b" are table rows in these documents. */
function rich(text, mark) {
  let html = "", rows = [];
  const flush = () => { if (rows.length) html += `<div class="scroll"><table class="grid">${rows.join("")}</table></div>`; rows = []; };
  for (const line of String(text).split("\n")) {
    const cls = mark?.(line) ? ' class="hit"' : "";
    if (/\S\s\|\s|^\|.*\|/.test(line)) { rows.push(`<tr${cls}>${line.replace(/^\s*\|\s?|\s?\|\s*$/g, "").split(/\s?\|\s?/).map(c => `<td>${esc(c)}</td>`).join("")}</tr>`); continue; }
    flush();
    html += line.trim() ? `<div${cls}>${esc(line)}</div>` : "";
  }
  flush();
  return html;
}
function linkRow(l) {
  if (!l) return "";
  const url = safeUrl(l.url), a = (href, key) => `<a href="${esc(href)}" target="_blank" rel="noopener">${t(key)}</a>`;
  return `<div class="links">${l.view ? a(l.view, "link.view") : ""}${url ? a(url, l.exact ? "link.exact" : "link.page") : ""}</div>`;
}
const route = (...parts) => "#" + parts.map(encodeURIComponent).join("/");
const back = (tab, key) => `<a class="back" href="${route(tab)}">← ${t(key)}</a>`;
const cut = (s, n) => s.length > n ? s.slice(0, n - 1) + "…" : s;

const table = (heads, rows) => `<div class="box scroll"><table><tr>${heads.map(h => `<th class="${h[1] || ""}">${t(h[0])}</th>`).join("")}</tr>${rows.map(r => `<tr>${r.map((c, i) => `<td class="${heads[i][1] || ""}">${c}</td>`).join("")}</tr>`).join("")}</table></div>`;
const named = (group, k) => has(`${group}.${k}`) ? t(`${group}.${k}`) : esc(k);
const word = k => {
  for (const g of ["word", "system", "purpose"]) if (has(`${g}.${k}`)) return t(`${g}.${k}`);
  const m = k.match(/^(train|valid)_(.*)/);
  return m ? t("word." + m[1], {k: named("track", m[2])}) : esc(k);
};
const flat = o => Object.entries(o || {}).map(([k, v]) => `${word(k)} ${v !== null && typeof v === "object" ? (Array.isArray(v) ? v.length : "(" + flat(v) + ")") : typeof v === "number" ? num(v) : esc(v)}`).join(", ");
const when = x => esc(x.replace("T", " "));
const sec = (x, digits = 2) => x === null || x === undefined ? "-" : t("seconds", {n: x.toFixed(digits)});
const percent = x => (x * 100).toFixed(1) + "%";

function pager(total, offset, size = VIEW.limits.page_size) {
  if (total <= size) return "";
  return `<div class="pager"><button class="plain" data-go="${offset - size}" ${offset ? "" : "disabled"}>${t("page.prev")}</button>
    <span>${num(offset + 1)}–${num(Math.min(total, offset + size))} / ${num(total)}</span>
    <button class="plain" data-go="${offset + size}" ${offset + size < total ? "" : "disabled"}>${t("page.next")}</button></div>`;
}

/* answer text: a small, escaped subset of markdown */
function render(text) {
  const inline = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\[(S\d+)\]/g, '<button class="cite" data-cite="$1" title="${t("cite.show")}">$1</button>');
  let html = "", list = false;
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
    if (m) { html += (list ? "" : "<ul>") + `<li>${inline(m[1])}</li>`; list = true; continue; }
    if (list) { html += "</ul>"; list = false; }
    if (line.trim()) html += `<p>${inline(line.replace(/^#+\s*/, ""))}</p>`;
  }
  return html + (list ? "</ul>" : "");
}
function verdictTable(vs, linked = true) {
  if (!vs.length) return "";
  return `<div class="box scroll verdicts"><table><tr><th>${t("col.item")}</th><th>${t("col.result")}</th><th>${t("col.reason")}</th></tr>` + vs.map(v =>
    `<tr><td>${esc(tr(v.item))}<br><b>${esc(v.value)}</b></td><td class="v ${VIEW.verdict_styles[v.verdict] || ""}">${esc(tr(v.verdict))}</td>
     <td>${esc(tr(v.reason))}<div class="dim">${esc(v.clause)} ${v.cite && linked ? `<button class="cite" data-cite="${esc(v.cite)}">${esc(v.cite)}</button>` : ""}</div></td></tr>`).join("") + "</table></div>";
}
/* Issuer, number, edition and page, as listed in config/web.json. A clause such as p.12 already says the page. */
function sourceLine(s) {
  const at = path => path.split(".").reduce((o, k) => o?.[k], s);
  return VIEW.source_line.map(([key, ...paths]) => {
    const v = paths.map(at).find(x => Array.isArray(x) ? x.length : x);
    return v && !(paths.includes("page_numbers") && s.clause) ? t(key, {d: Array.isArray(v) ? v.join(", ") : v}) : "";
  }).filter(Boolean);
}
function sourceItem(s) {
  return `<details class="src" id="src-${esc(s.cite || s.id)}"><summary>${s.cite ? `<b>${esc(s.cite)}</b> ` : ""}${esc(s.title)} ${esc(s.clause)} ${esc(s.clause_title)}
    <div class="sub">${esc([s.via && t("via." + s.via), s.published && t("src.published", {d: s.published}), ...sourceLine(s), s.from && t("src.from", {c: s.from})].filter(Boolean).join(" · "))}</div></summary>
    ${s.caution ? `<div class="caution">${esc(tr(s.caution))}</div>` : ""}<div class="rich" lang="ko">${rich(s.text)}</div>
    ${linkRow(s.links)}</details>`;
}

/* A page drawn from one address each time it opens. */
const page = (box, url, draw) => async () => { $(box).innerHTML = draw(await getJson(url)); };
