"use strict";
/* View preferences: language, theme and panel sizes. Loaded in <head>, so the page never flashes the wrong theme. */
const SETUP = JSON.parse(document.getElementById("setup").textContent);
const VIEW = SETUP.view;                 // config/web.json
const store = {
  get(k) { try { return localStorage.getItem("aec." + k); } catch { return null; } },
  set(k, v) { try { v === null ? localStorage.removeItem("aec." + k) : localStorage.setItem("aec." + k, v); } catch { /* private window */ } },
};

/* language */
const LANGS = Object.keys(SETUP.packs);
let lang = LANGS.includes(store.get("language")) ? store.get("language") : VIEW.language;
const pack = () => SETUP.packs[lang];
const t = (key, vars = {}) => (pack().text[key] ?? SETUP.packs[VIEW.language].text[key] ?? key).replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m);
const has = key => key in pack().text;
/* Fixed Korean wording from the server. Clause text itself is never translated. */
const rules = {};
function tr(text) {
  const p = pack();
  if (!p.terms || !text) return String(text ?? "");
  const r = rules[lang] ??= (() => {
    const longest = o => Object.entries(o).sort((a, b) => b[0].length - a[0].length);
    const quote = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const words = longest(p.terms);
    return {phrases: longest(p.phrases), patterns: p.patterns.map(([a, b]) => [RegExp(a, "g"), b]), terms: p.terms,
      word: RegExp(`(?<![가-힣])(${words.map(w => quote(w[0])).join("|")})(?![가-힣])`, "g")};
  })();
  let s = String(text);
  for (const [a, b] of r.phrases) s = s.replaceAll(a, () => b);
  for (const [a, b] of r.patterns) s = s.replace(a, b);
  s = s.replace(r.word, w => r.terms[w]);
  return s[0].toUpperCase() + s.slice(1);
}
const onLanguage = [];
function applyLanguage() {
  document.documentElement.lang = lang;
  document.title = t("title");
  document.querySelectorAll("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  document.querySelectorAll("[data-t-title]").forEach(e => e.title = t(e.dataset.tTitle));
  document.querySelectorAll("[data-t-placeholder]").forEach(e => e.placeholder = t(e.dataset.tPlaceholder));
  document.querySelectorAll("[data-t-label]").forEach(e => e.setAttribute("aria-label", t(e.dataset.tLabel)));
  const next = LANGS[(LANGS.indexOf(lang) + 1) % LANGS.length], b = document.getElementById("language");
  b.textContent = SETUP.packs[next].name; b.lang = next;
  labelTheme();
  onLanguage.forEach(f => f());
}

/* theme: follows the system until the reader picks one */
const systemDark = matchMedia("(prefers-color-scheme:dark)");
const theme = () => store.get("theme") || (VIEW.theme !== "auto" ? VIEW.theme : systemDark.matches ? "dark" : "light");
function applyTheme() { document.documentElement.dataset.theme = theme(); labelTheme(); }
function labelTheme() {
  const b = document.getElementById("theme");
  if (!b) return;
  const dark = theme() === "dark";
  b.textContent = dark ? "☀" : "☾"; b.title = t(dark ? "theme.light" : "theme.dark"); b.setAttribute("aria-label", b.title);
}
applyTheme();
systemDark.addEventListener("change", applyTheme);

/* splitters: each drives one CSS variable, --<name>, in pixels */
const sizes = {};
for (const [k, v] of Object.entries(VIEW.panels)) if (v.size) sizes[k] = Number(store.get("panel." + k)) || v.size;
const showSize = k => document.documentElement.style.setProperty("--" + k, sizes[k] + "px");
Object.keys(sizes).forEach(showSize);
function initSplit(bar) {
  const name = bar.dataset.split, sign = bar.dataset.edge === "start" ? -1 : 1, col = bar.classList.contains("col"), {size, min, keep} = VIEW.panels[name];
  const room = () => (col ? bar.parentElement.clientWidth : bar.parentElement.clientHeight);
  const max = () => Math.max(min, room() - keep);
  const clamp = v => Math.round(Math.min(max(), Math.max(min, v)));
  const aria = () => { bar.setAttribute("aria-valuemin", min); bar.setAttribute("aria-valuemax", max()); bar.setAttribute("aria-valuenow", clamp(sizes[name])); };
  const set = (v, save = true) => { sizes[name] = clamp(v); showSize(name); aria(); if (save) store.set("panel." + name, sizes[name]); };
  let from = null;
  bar.addEventListener("pointerdown", e => {
    if (e.button) return;
    e.preventDefault(); bar.setPointerCapture(e.pointerId);
    from = {at: col ? e.clientX : e.clientY, size: clamp(sizes[name])};
    bar.classList.add("active"); document.body.classList.add(col ? "drag-col" : "drag-row");
  });
  bar.addEventListener("pointermove", e => { if (from) set(from.size + sign * (from.at - (col ? e.clientX : e.clientY)), false); });
  const stop = () => { if (!from) return; from = null; bar.classList.remove("active"); document.body.classList.remove("drag-col", "drag-row"); store.set("panel." + name, sizes[name]); };
  bar.addEventListener("pointerup", stop); bar.addEventListener("pointercancel", stop); bar.addEventListener("lostpointercapture", stop);
  bar.addEventListener("dblclick", () => { set(size, false); store.set("panel." + name, null); });
  bar.addEventListener("keydown", e => {
    const step = {[col ? "ArrowLeft" : "ArrowUp"]: 24, [col ? "ArrowRight" : "ArrowDown"]: -24}[e.key];
    if (step) set(clamp(sizes[name]) + sign * step); else if (e.key === "Home") set(min); else if (e.key === "End") set(max()); else return;
    e.preventDefault();
  });
  /* A smaller window shrinks what is shown, not the remembered size. */
  new ResizeObserver(() => { if (from || !room()) return; document.documentElement.style.setProperty("--" + name, clamp(sizes[name]) + "px"); aria(); }).observe(bar.parentElement);
}
