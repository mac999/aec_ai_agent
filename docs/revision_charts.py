"""Before/after charts of revision 0.6: the 678 frozen questions on the demo model, and the 24-question topic check.

Before: output/demo/evaluation/agent.jsonl (0.5). After: output/demo/evaluation_r06/agent.jsonl (0.6).
Both use the demo server's Q4 model at temperature 0.
"""
import json
import sys
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import aec_agent  # noqa: E402,F401
from aec_agent.config import load  # noqa: E402
from aec_agent.evaluation import Evaluator, mcnemar, wilson  # noqa: E402

OUT = ROOT / "docs" / "images"
BLUE, ORANGE, GREEN, GREY = "#3f8fe8", "#e06c2c", "#17a57f", "#7d8780"             # as docs/charts.py
BACK, INK, MUTED, GRID = "#121613", "#e7ece8", "#9faba2", "#2c342e"
plt.rcParams.update({"font.size": 11, "figure.facecolor": BACK, "axes.facecolor": BACK, "savefig.facecolor": BACK, "axes.titlecolor": INK,
                     "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})

RUNS = {"0.5": ROOT / "output/demo/evaluation/agent.jsonl", "0.6": ROOT / "output/demo/evaluation_r06/agent.jsonl"}
# Verdict lines of the topic check (docs/topic_check.md), sorted by hand from the printed output of each run.
TOPICS = {"0.5": {"Right verdict": 13, "No verdict needed": 7, "Undetermined by mistake": 2, "Needless extra line": 2, "Wrong limit": 0},
          "0.6": {"Right verdict": 16, "No verdict needed": 6, "Undetermined by mistake": 0, "Needless extra line": 1, "Wrong limit": 1}}
TOPIC_COLORS = {"Right verdict": BLUE, "No verdict needed": GREY, "Undetermined by mistake": ORANGE, "Needless extra line": "#d9a63a", "Wrong limit": "#d9534f"}


def graded():
    ev = Evaluator(load())
    gold = {i["id"]: i for items in ev.items.values() for i in items}
    out = {}
    for name, path in RUNS.items():
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        out[name] = {r["id"]: (r["usecase"], ev.grade(r, gold[r["id"]]), r.get("seconds"), r["id"].startswith("uc_image")) for r in rows}
    return out


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12)
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)


def accuracy(g):
    a, b = g["0.5"], g["0.6"]
    ids = sorted(a.keys() & b.keys())
    cases = sorted({a[i][0] for i in ids})
    acc = {v: {u: sum(g[v][i][1] for i in ids if a[i][0] == u) / sum(a[i][0] == u for i in ids) for u in cases} for v in g}
    cases.sort(key=lambda u: acc["0.6"][u] - acc["0.5"][u], reverse=True)
    fig, (l, r) = plt.subplots(1, 2, figsize=(12.5, 5.2), width_ratios=(1, 1.9))
    tot = {v: sum(g[v][i][1] for i in ids) for v in g}
    wins, losses = sum(b[i][1] and not a[i][1] for i in ids), sum(a[i][1] and not b[i][1] for i in ids)
    for k, (v, c) in enumerate((("0.5", GREY), ("0.6", BLUE))):
        lo, hi = wilson(tot[v], len(ids))
        p = tot[v] / len(ids)
        l.bar(k, p, color=c, width=.6, zorder=2)
        l.errorbar(k, p, yerr=[[p - lo], [hi - p]], color=INK, capsize=6, zorder=3)
        l.annotate(f"{p:.1%}\n{tot[v]}/{len(ids)}", (k, hi), xytext=(0, 6), textcoords="offset points", ha="center")
    l.set_xticks([0, 1], ["Revision 0.5", "Revision 0.6"])
    l.set_ylim(.8, 1.0)
    l.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    l.grid(axis="y", color=GRID, zorder=0)
    pv = mcnemar(wins, losses)
    style(l, f"All questions: {wins} gained, {losses} lost, " + ("p < 0.001" if pv < 1e-3 else f"p = {pv:.3f}"))
    y = range(len(cases))
    r.hlines(y, [acc["0.5"][u] for u in cases], [acc["0.6"][u] for u in cases], color=MUTED, zorder=1)
    r.scatter([acc["0.5"][u] for u in cases], y, s=70, color=GREY, zorder=2, label="Revision 0.5")
    r.scatter([acc["0.6"][u] for u in cases], y, s=70, color=BLUE, zorder=3, label="Revision 0.6")
    for k, u in enumerate(cases):
        n = sum(a[i][0] == u for i in ids)
        d = acc["0.6"][u] - acc["0.5"][u]
        r.annotate(f"{d:+.1%}" if d else "±0", (max(acc["0.5"][u], acc["0.6"][u]), k), xytext=(8, 0), textcoords="offset points", va="center",
                   color=GREEN if d > 0 else ("#d9534f" if d < 0 else MUTED))
    r.set_yticks(list(y), [f"{u.removeprefix('uc_')} ({sum(a[i][0] == u for i in ids)})" for u in cases])
    r.invert_yaxis()
    r.set_xlim(min(min(acc[v].values()) for v in acc) - .05, 1.08)
    r.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    r.grid(axis="x", color=GRID, zorder=0)
    r.legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(0, .99), borderpad=0)
    style(r, "")
    r.set_title("By use case (questions)", loc="left", fontsize=12, pad=26)
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "revision_accuracy.png", dpi=150)
    return {"n": len(ids), "before": tot["0.5"], "after": tot["0.6"], "wins": wins, "losses": losses, "p": mcnemar(wins, losses),
            "cases": {u: (round(acc["0.5"][u], 3), round(acc["0.6"][u], 3)) for u in cases}}


def topics():
    fig, ax = plt.subplots(figsize=(12, 2.6))
    for k, v in enumerate(("0.5", "0.6")):
        left = 0
        for name, n in TOPICS[v].items():
            if n:
                ax.barh(k, n, left=left, color=TOPIC_COLORS[name], height=.6, edgecolor=BACK, linewidth=2)
                ax.annotate(str(n), (left + n / 2, k), ha="center", va="center", color=BACK if name != "No verdict needed" else INK, fontweight="bold")
            left += n
    ax.set_yticks([0, 1], ["Revision 0.5", "Revision 0.6"])
    ax.invert_yaxis()
    ax.set_xlim(0, 24)
    ax.set_xlabel("Questions (24 topics)")
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in TOPIC_COLORS.values()], TOPIC_COLORS, frameon=False, ncols=5,
              loc="lower left", bbox_to_anchor=(0, 1.0), borderpad=0, fontsize=10)
    style(ax, "")
    fig.tight_layout()
    fig.savefig(OUT / "revision_topics.png", dpi=150)


def latency(g):
    fig, axes = plt.subplots(1, 2, figsize=(12, 2.6))
    for ax, photo in zip(axes, (False, True)):
        vals = [median(x[2] for x in g[v].values() if x[3] == photo and x[2] is not None) for v in ("0.5", "0.6")]
        ax.barh([0, 1], vals, color=[GREY, BLUE], height=.6, zorder=2)
        for k, s in enumerate(vals):
            ax.annotate(f"{s:.1f} s", (s, k), xytext=(5, 0), textcoords="offset points", va="center")
        ax.set_yticks([0, 1], ["0.5 (RTX PRO 6000, 6 at a time)", "0.6 (A40, 4 at a time)"])
        ax.invert_yaxis()
        ax.set_xlim(0, max(vals) * 1.25)
        ax.grid(axis="x", color=GRID, zorder=0)
        style(ax, f"{'Photo' if photo else 'Text'} questions, median seconds")
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "revision_latency.png", dpi=150)


if __name__ == "__main__":
    g = graded()
    print(json.dumps(accuracy(g), ensure_ascii=False))
    topics()
    latency(g)
