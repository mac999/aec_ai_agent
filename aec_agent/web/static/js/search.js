"use strict";
/* search */
let found = null;
function drawFound() {
  if (found) $("#found").innerHTML = found.length ? found.map(sourceItem).join("") : `<p class="dim">${t("find.none")}</p>`;
}
$("#find").onsubmit = async e => {
  e.preventDefault();
  try { found = await getJson("/api/search?q=" + encodeURIComponent($("#fq").value)); drawFound(); }
  catch { found = null; $("#found").textContent = t("find.failed"); }
};
onLanguage.push(drawFound);
