"use strict";
/* A document by clause, opened at the clause that was cited. */
async function drawDocument() {
  const d = SETUP.doc, box = $("#text"), flat = s => s.replace(/\s+/g, "");
  let sections;
  try { sections = await getJson("/api/document?" + new URLSearchParams({id: d.id})); }
  catch { box.textContent = t("doc.failed"); return; }
  const cited = new Set(d.text.split("\n").map(flat).filter(x => x.length > 3));
  const score = s => s.id ? +(s.id === d.chunk) : s.no !== d.clause ? 0 : 1 + s.text.split("\n").filter(l => cited.has(flat(l))).length;
  const at = sections.reduce((best, s, i) => score(s) > score(sections[best]) ? i : best, 0);
  $("#toc").innerHTML = sections.map((s, i) => `<a href="#s${i}" class="d${(s.no.match(/\./g) || []).length}${i === at ? " on" : ""}">${esc([s.no, s.title].filter(Boolean).join(" ") || t("doc.part", {n: i + 1}))}</a>`).join("");
  box.innerHTML = sections.map((s, i) => `<section id="s${i}"${i === at ? ' class="target"' : ""}><h3>${esc([s.no, s.title].filter(Boolean).join(" ") || t("doc.part", {n: i + 1}))}</h3>
    <div class="rich">${rich(s.text, i === at && !s.id ? l => cited.has(flat(l)) : null)}</div></section>`).join("");
  $("#toc").onclick = e => { const a = e.target.closest("a"); if (a) { $("#toc .on")?.classList.remove("on"); a.classList.add("on"); } };
  const target = $(".target"), first = $(".hit", target) || target;
  const go = () => { box.scrollTop = target.offsetTop - 12; if (first.getBoundingClientRect().bottom > innerHeight) first.scrollIntoView({block: "center"}); $("#toc .on").scrollIntoView({block: "center"}); };
  if (!location.hash) go();
}

/* A PDF as page pictures, so it opens at the cited page in any browser. */
function drawPages() {
  const box = $("#number"), img = $("#sheet"), src = n => "/api/document/page?" + new URLSearchParams({id: SETUP.doc.id, n});
  const go = n => {
    n = Math.min(SETUP.pages, Math.max(1, Math.round(n) || 1));
    box.value = n; img.src = src(n); img.alt = `${SETUP.doc.title} p.${n}`; $(".sheet").scrollTop = 0;
    $("#file").href = $("#file").href.replace(/#.*/, "#page=" + n);
  };
  box.onchange = () => go(+box.value);
  document.querySelectorAll("[data-step]").forEach(b => b.onclick = () => go(+box.value + +b.dataset.step));
  addEventListener("keydown", e => { if (e.target !== box && !e.target.closest?.("[data-split]") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) go(+box.value + (e.key === "ArrowLeft" ? -1 : 1)); });
  go(SETUP.number);
}
const drawSource = () => $("#source").textContent = sourceLine(SETUP.doc).join(" · ");
applyLanguage();
drawSource();
onLanguage.push(drawSource);
document.title = `${SETUP.doc.title} ${SETUP.doc.clause}`;
onLanguage.push(() => document.title = `${SETUP.doc.title} ${SETUP.doc.clause}`);
SETUP.pages ? drawPages() : drawDocument();
