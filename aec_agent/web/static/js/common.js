"use strict";
/* Small helpers every page uses. */
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
const safeUrl = u => /^https?:\/\//.test(u || "") ? u : "";
const num = n => Number(n).toLocaleString(pack().locale);
const getJson = async u => { const r = await fetch(u); if (!r.ok) throw Error(r.status); return r.json(); };
$("#theme").onclick = () => { store.set("theme", theme() === "dark" ? "light" : "dark"); applyTheme(); };
$("#language").onclick = () => { lang = LANGS[(LANGS.indexOf(lang) + 1) % LANGS.length]; store.set("language", lang); applyLanguage(); };
document.querySelectorAll("[data-split]").forEach(initSplit);
