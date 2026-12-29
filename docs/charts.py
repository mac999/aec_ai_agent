"""Draws the README charts of data size and response time from output/."""
import json
from collections import Counter
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
BLUE, ORANGE, INK, MUTED, GRID = "#247de0", "#f37430", "#1a1a1a", "#5f5f5f", "#e4e4e4"
NAMES = {"geotech": "Geotechnical", "road": "Road", "tunnel": "Tunnel", "bridge": "Bridge",
         "02_specifications_kcs": "Specifications (KCS)", "01_design_standards_kds": "Design standards (KDS)",
         "05_structures_and_facilities": "Structures, facilities", "03_safety_and_disaster": "Safety, disaster",
         "04_quality_and_inspection": "Quality, inspection"}
plt.rcParams.update({"font.size": 11, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})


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


def latency():
    systems = {"model_only": "Model only", "rag_bm25": "RAG BM25", "rag_hybrid": "RAG hybrid", "agent": "Agent (graph + rules)"}
    fig, axes = plt.subplots(1, 2, figsize=(12, 2.9), sharey=True)
    for ax, photo in zip(axes, (False, True)):
        got = {s: [r["seconds"] for r in rows(f"evaluation/{s}.jsonl") if r["id"].startswith("uc_image") == photo] for s in systems}
        size = {len(v) for v in got.values()}
        print("photo" if photo else "text", size, {k: round(median(v), 2) for k, v in got.items()})
        bars(ax, list(systems.values()), [median(v) for v in got.values()], BLUE,
             f"{'Photo' if photo else 'Text'} questions (n = {size.pop()})", "Median seconds per question", "{:.1f}".format)
    fig.tight_layout(w_pad=3)
    fig.savefig(OUT / "latency.png", dpi=150)


data()
latency()
