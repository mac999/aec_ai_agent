"""Draws the README charts of data size, accuracy and response time from output/, on a dark background."""
import json
from collections import Counter
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
BLUE, ORANGE, GREEN, GREY = "#3f8fe8", "#e06c2c", "#17a57f", "#7d8780"
BACK, INK, MUTED, GRID = "#121613", "#e7ece8", "#9faba2", "#2c342e"          # the dark colours of config/web.json
NAMES = {"geotech": "Geotechnical", "road": "Road", "tunnel": "Tunnel", "bridge": "Bridge",
         "02_specifications_kcs": "Specifications (KCS)", "01_design_standards_kds": "Design standards (KDS)",
         "05_structures_and_facilities": "Structures, facilities", "03_safety_and_disaster": "Safety, disaster",
         "04_quality_and_inspection": "Quality, inspection"}
SYSTEMS = {"agent": ("Agent (graph + rules)", BLUE), "rag_hybrid": ("RAG hybrid", ORANGE), "rag_bm25": ("RAG BM25", GREY), "model_only": ("Model only", GREEN)}
plt.rcParams.update({"font.size": 11, "figure.facecolor": BACK, "axes.facecolor": BACK, "savefig.facecolor": BACK, "axes.titlecolor": INK, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})


def rows(path):
    with open(ROOT / "output" / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def bars(ax, labels, values, colors, title, xlabel, text):
    ax.barh(range(len(values)), values, height=.62, color=colors, zorder=2)
    for i, v in enumerate(values):
        ax.annotate(text(v), (v, i), xytext=(5, 0), textcoords="offset points", va="center")
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.16)
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", color=GRID, zorder=0)
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)


def data():
    n = Counter((r["origin"], r["category"]) for r in rows("corpus/chunks.jsonl") if r["current"]).most_common()
    n.sort(key=lambda x: (x[0][0] != "collected", -x[1]))
    made = json.loads((ROOT / "output/state.json").read_text(encoding="utf-8"))["datasets"]["counts"]["finetune"]
    kinds = [(k, made[f"train_{k}"] + made[f"valid_{k}"]) for k in ("sft", "star", "rlvr", "dapt", "dpo")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), width_ratios=(1.5, 1))
    bars(a, [NAMES[c] for (_, c), _ in n], [v for _, v in n], [BLUE if o == "collected" else ORANGE for (o, _), _ in n],
         f"Passages in search (n = {sum(v for _, v in n):,})", "Passages", "{:,}".format)
    a.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, ORANGE)], ["Collected for this project", "v0.5.4 corpus"],
             frameon=False, loc="lower right")
    bars(b, [k.upper() for k, _ in kinds], [v for _, v in kinds], BLUE, "Fine-tuning rows by dataset", "Rows", "{:,}".format)
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "data.png", dpi=150)


def accuracy():
    table = {(r["usecase"], r["system"]): r for r in json.loads((ROOT / "output/evaluation/summary.json").read_text(encoding="utf-8"))["table"]}
    cases = sorted({u for u, _ in table} - {"all"}, key=lambda u: -table[u, "agent"]["accuracy"])
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5), width_ratios=(1, 1.5))
    bars(a, [n for n, _ in SYSTEMS.values()], [table["all", s]["accuracy"] for s in SYSTEMS], [c for _, c in SYSTEMS.values()],
         f"All questions (n = {table['all', 'agent']['n']})", "Accuracy", "{:.3f}".format)
    for s, size in (("model_only", 70), ("rag_hybrid", 150), ("agent", 55)):          # equal values show as a ring
        b.scatter([table[u, s]["accuracy"] for u in cases], range(len(cases)), s=size, color=SYSTEMS[s][1], edgecolor=BACK, zorder=3,
                  label=SYSTEMS[s][0])
    b.set_yticks(range(len(cases)), [f"{u.removeprefix('uc_')} ({table[u, 'agent']['n']})" for u in cases])
    b.invert_yaxis()
    b.set_xlim(-.03, 1.05)
    b.set_xlabel("Accuracy")
    b.set_title("By use case (questions)", loc="left", fontsize=12, pad=30)
    b.legend(frameon=False, ncols=3, loc="lower left", bbox_to_anchor=(-.02, .99), handletextpad=.1, columnspacing=1.2, borderpad=0)
    b.grid(axis="x", color=GRID, zorder=0)
    b.tick_params(length=0)
    b.spines[:].set_visible(False)
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "evaluation.png", dpi=150)


def latency():
    fig, axes = plt.subplots(1, 2, figsize=(12, 2.9))
    for ax, photo in zip(axes, (False, True)):
        got = [[r["seconds"] for r in rows(f"evaluation/{s}.jsonl") if r["id"].startswith("uc_image") == photo] for s in SYSTEMS]
        bars(ax, [n for n, _ in SYSTEMS.values()], [median(v) for v in got], BLUE,
             f"{'Photo' if photo else 'Text'} questions (n = {len(got[0])})", "Median seconds per question", "{:.1f}".format)
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "latency.png", dpi=150)


data()
accuracy()
latency()
