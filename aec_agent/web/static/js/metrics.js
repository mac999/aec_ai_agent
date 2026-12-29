"use strict";
const loadPerf = page("#perf", "/api/metrics", d => {
  const s = d.summary, dist = (name, x) => [name, num(x.n), sec(x.p50), sec(x.p95), sec(x.max)];
  return (s.requests ? `<h2>${t("perf.latency")} <span class="dim">${t("perf.recent", {n: num(s.requests), e: num(s.errors)})}</span></h2>` +
    table([["col.section"], ["col.n", "n"], ["col.median", "n"], ["95%", "n"], ["col.max", "n"]], [dist(`<b>${t("all")}</b>`, s.total), dist(t("perf.first"), s.first_token), ...Object.entries(s.steps).map(([k, x]) => dist(named("step", k), x))]) +
    `<h2>${t("perf.calls")}</h2>` + table([["col.model"], ["col.purpose"], ["col.calls", "n"], ["col.median", "n"], ["col.in", "n"], ["col.out", "n"], ["col.tps", "n"]], s.models.map(m => [esc(m.model), named("kind", m.kind), num(m.calls), sec(m.p50), num(m.input_tokens), num(m.output_tokens), m.tokens_per_second ? m.tokens_per_second.toFixed(0) : "-"])) +
    `<h2>${t("perf.requests")}</h2>` + table([["col.time"], ["col.source"], ["col.images", "n"], ["col.verdicts"], ["col.ghost", "n"], ["col.first", "n"], ["col.total", "n"]], d.recent.map(r => [when(r.time), esc(r.source), num(r.images), r.error ? `<span class="v bad">${esc(r.error)}</span>` : esc(Object.entries(r.verdicts).map(([k, v]) => `${tr(k)} ${v}`).join(", ") || "-"), num(r.ghost), sec(r.first_token), sec(r.seconds)]))
    : `<p class="dim">${t("perf.none")}</p>`) +
    (d.evaluations.length ? `<h2>${t("perf.evaluations")}</h2>` + table([["col.time"], ["col.accuracy"]], d.evaluations.map(e => [when(e.time), Object.entries(e.systems).map(([k, v]) => `${named("system", k)} ${v.accuracy.all === undefined ? t("perf.partial") : percent(v.accuracy.all)}`).join(", ")])) : "") +
    (d.stages.length ? `<h2>${t("perf.stages")}</h2>` + table([["col.time"], ["col.stage"], ["col.elapsed", "n"]], d.stages.map(x => [when(x.time), named("stage", x.stage), sec(x.seconds)])) : "");
});
