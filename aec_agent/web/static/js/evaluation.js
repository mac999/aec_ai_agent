"use strict";
/* Scores by use case, then each question with its key and every answer. */
const loadEval = page("#eval", "/api/evaluation", ({summary: s, usecases}) => {
  if (!s) return `<h2>${t("eval.keys")}</h2>` + table([["col.purpose"], ["col.items", "n"]], usecases.map(u => [`<a href="${route("eval", u.id)}">${esc(tr(u.title))}</a>`, num(u.items)])) + `<p class="dim">${t("eval.none")}</p>`;
  const systems = [...new Set(s.table.map(c => c.system))], cell = (u, y) => s.table.find(c => c.usecase === u && c.system === y);
  const grid = (key, note) => table([["col.purpose"], ["col.items", "n"], ...systems.map(y => [has("system." + y) ? "system." + y : esc(y), "n"])], [...Object.keys(s.keys), "all"].map(u => {
    const best = Math.max(...systems.map(y => cell(u, y)?.[key] ?? 0));
    return [`<a href="${route("eval", u)}">${u === "all" ? `<b>${t("all")}</b>` : esc(tr(s.titles[u]))}</a>`, num(cell(u, systems[0]).n), ...systems.map(y => {
      const c = cell(u, y);
      if (!c || c.n < cell(u, systems[0]).n) return "-";
      const v = c[key];
      return `<span class="${v === best ? "best" : ""}">${percent(v)}</span>${note && c.p < VIEW.evaluation.significance ? " *" : ""}<div class="bar"><i style="width:${v * 100}%"></i></div>`;
    })];
  }));
  return `<h2>${t("eval.accuracy")}</h2><p class="dim">${t("eval.click")}</p>` + grid("accuracy", true) + `<p class="dim">${esc(t("eval.star", {s: named("system", s.baseline), p: VIEW.evaluation.significance}))}</p>
    <h2>${t("eval.evidence")}</h2>` + grid("evidence_any", false);
});

const goldText = g => g.verdict ? tr(g.verdict) + (g.missing?.length ? ` (${t("review.missing", {s: g.missing.join(", ")})})` : "") : `${num(g.value)}${g.unit}`;
const tick = r => r === undefined ? "-" : r ? `<span class="v ok" title="${t("review.right")}">○</span>` : `<span class="v bad" title="${t("review.wrong")}">✕</span>`;

async function drawReview(usecase) {
  const box = $("#eval"), [items, {summary, usecases}] = await Promise.all([getJson("/api/evaluation/items?" + new URLSearchParams({usecase})), getJson("/api/evaluation")]);
  const order = (summary?.table || []).map(c => c.system), systems = Object.keys(Object.assign({}, ...items.map(i => i.right))).sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const title = usecase === "all" ? t("all") : tr(usecases.find(u => u.id === usecase)?.title || usecase);
  const base = summary?.baseline, last = systems.includes(VIEW.evaluation.main_system) ? VIEW.evaluation.main_system : systems.at(-1), sys = s => named("system", s);
  box.innerHTML = `${back("eval", "tab.eval")}<h2>${esc(title)} <span class="dim">${t("review.count", {n: num(items.length)})}</span></h2><p class="dim">${t("review.explain")}</p>
    <form class="finder"><input aria-label="${t("find")}" placeholder="${t("review.hint")}"><select aria-label="${t("review.filter")}">
      <option value="">${t("review.every")}</option>${systems.map(s => `<option value="wrong:${esc(s)}">${t("review.wrongBy", {s: sys(s)})}</option>`).join("")}
      ${base && base !== last ? `<option value="won">${t("review.won", {a: sys(last), b: sys(base)})}</option><option value="lost">${t("review.lost", {a: sys(last), b: sys(base)})}</option>` : ""}</select><button>${t("find")}</button></form><div class="list"></div>`;
  const form = $(".finder", box), list = $(".list", box);
  const draw = (offset = 0) => {
    const words = $("input", form).value.toLowerCase().split(/\s+/).filter(Boolean), f = $("select", form).value;
    const hits = items.filter(i => words.every(w => (i.question + goldText(i.gold)).toLowerCase().includes(w)) &&
      (!f || (f === "won" ? i.right[last] && i.right[base] === false : f === "lost" ? i.right[last] === false && i.right[base] : i.right[f.slice(6)] === false)));
    list.innerHTML = `<p class="dim">${t("found", {n: num(hits.length)})}</p>` + (hits.length ? table([["field.question"], ["review.gold", "s"], ...systems.map(s => [has("system." + s) ? "system." + s : esc(s), "c"])],
      hits.slice(offset, offset + VIEW.limits.review_page_size).map(i => [`<button class="open" data-item="${esc(i.id)}" aria-expanded="false">${i.image ? "▣ " : ""}${esc(i.question)}</button>`, `<b>${esc(goldText(i.gold))}</b>`, ...systems.map(s => tick(i.right[s]))])) + pager(hits.length, offset, VIEW.limits.review_page_size) : "");
  };
  form.onsubmit = e => { e.preventDefault(); draw(); };
  $("select", form).onchange = () => draw();
  list.onclick = async e => {
    const go = e.target.closest("[data-go]"), b = e.target.closest("[data-item]");
    if (go) { draw(+go.dataset.go); box.closest(".page").scrollTop = 0; }
    if (!b) return;
    const row = b.closest("tr"), open = row.nextElementSibling?.classList.contains("detail");
    b.setAttribute("aria-expanded", !open);
    if (open) return row.nextElementSibling.remove();
    const el = document.createElement("tr");
    el.className = "detail"; el.innerHTML = `<td colspan="${systems.length + 2}">${t("loading")}</td>`;
    row.after(el);
    try { el.firstChild.innerHTML = detail(await getJson("/api/evaluation/item?" + new URLSearchParams({id: b.dataset.item}))); }
    catch { el.firstChild.textContent = t("eval.failed"); }
  };
  draw();
}

function detail(d) {
  const flat = s => s.replace(/\s+/g, ""), want = d.evidence.map(flat);
  /* The key stores the evidence without spaces; a line is marked when it holds part of it. */
  const mark = line => { const l = flat(line); return l.length > 5 && want.some(w => l.includes(w) || w.includes(l)); };
  return `<div class="key"><div class="field look-good"><b>${t("review.gold")}</b><div class="big">${esc(goldText(d.gold))}</div><div class="dim">${t("review.rule." + d.grader)}</div></div>
      ${d.image ? `<a href="/api/evaluation/image?id=${encodeURIComponent(d.id)}" target="_blank"><img src="/api/evaluation/image?id=${encodeURIComponent(d.id)}" alt="${t("review.photo")}" loading="lazy"></a>` : ""}</div>
    <div class="field"><b>${t("review.source")}</b><div>${esc(d.source ? [d.source.title, d.source.clause, d.source.clause_title].filter(Boolean).join(" ") : d.doc)}</div>
      ${d.source ? `<details class="field long"><summary>${t("review.passage")}</summary><div class="rich">${rich(d.source.text, mark)}</div></details>${linkRow(d.source.links)}` : `<div class="dim">${esc(d.evidence.join(" / "))}</div>`}</div>
    <h3>${t("review.answers")}</h3><div class="answers">${d.answers.map(a => `<section class="${a.right ? "right" : "wrong"}"><h4>${tick(a.right)} ${named("system", a.system)}
        <span class="dim">${[a.seconds ? sec(a.seconds, 1) : "", a.rank ? t("review.rank", {n: a.rank}) : t("review.norank")].filter(Boolean).join(" · ")}</span></h4>
      ${a.error ? `<p class="v bad">${esc(a.error)}</p>` : ""}${verdictTable(a.verdicts || [], false)}<div class="body">${render(a.answer || "")}</div>
      ${a.sources.length ? `<details class="field long"><summary>${t("sources")} ${num(a.sources.length)}</summary><ol>${a.sources.map(s => `<li><a href="${esc(s.links.view)}" target="_blank">${esc([s.title, s.clause, s.clause_title].filter(Boolean).join(" "))}</a></li>`).join("")}</ol></details>` : ""}</section>`).join("")}</div>`;
}
