"use strict";
/* The address holds what is open, so back, reload and links work: #data/finetune/train_sft, #eval/uc_x */
const PAGES = {
  data: {box: "#data", failed: "data.failed", open: (a, b, c, d) => a === "graph" ? (b === "node" ? drawNode(c) : b === "map" ? drawMap(c, d) : drawGraphList(b, c)) : a ? drawDataset(a, b) : loadData()},
  eval: {box: "#eval", failed: "eval.failed", open: a => a ? drawReview(a) : loadEval()},
  flow: {box: "#flow-note", failed: "flow.failed", open: () => loadFlows()},
  perf: {box: "#perf", failed: "perf.failed", open: () => loadPerf()},
};
let opened = null;
async function openRoute() {
  const [tab, ...rest] = location.hash.slice(1).split("/").map(decodeURIComponent), name = VIEW.tabs.includes(tab) ? tab : VIEW.tabs[0];
  document.querySelectorAll("[data-tab]").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === name));
  document.querySelectorAll(".tab").forEach(x => x.hidden = x.id !== "tab-" + name);
  if (opened !== location.hash) $("#tab-" + name).scrollTop = 0;
  opened = location.hash;
  const page = PAGES[name];
  if (!page) return;
  const box = $(page.box);
  if (name !== "flow") clearTimeout(FLOW.timer);
  delete box.dataset.t; box.className = "";
  try { await page.open(...rest); } catch (e) { console.error(e); box.textContent = t(page.failed); }
}
document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => { const h = route(b.dataset.tab); location.hash === h ? openRoute() : location.hash = h; });
addEventListener("hashchange", openRoute);
onLanguage.push(() => { $("#meta").textContent = t("meta", {n: num(SETUP.documents), model: SETUP.model}); openRoute(); });
applyLanguage();
