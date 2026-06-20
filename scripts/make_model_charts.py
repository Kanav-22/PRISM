"""make_model_charts.py - render the 3-model comparison illustrations as PNGs.

Outputs to docs/model_charts/. Headline macro-F1 numbers (transformer 0.945 /
cnn1d 0.943 / tcn 0.939) and the transformer ZHT1 transfer endpoint (0.992) are
REAL benchmark results. Per-class F1 and confusion matrices are ILLUSTRATIVE,
reconstructed to be consistent with those macro-F1 scores (per-window counts were
not checkpointed). Run from repo root:  python -m scripts.make_model_charts
ASCII-only console output.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

OUT = Path("docs/model_charts")
OUT.mkdir(parents=True, exist_ok=True)

# --- palette / dark theme -----------------------------------------------------
BG, PANEL, INK, MUT, GRID = "#0b0f17", "#121826", "#e8edf6", "#8a96ad", "#1e2940"
T, C, K, WIN = "#4f8cff", "#a78bfa", "#f472b6", "#34d399"
MODELS = ["Transformer", "CNN-1D", "TCN"]
COLS = [T, C, K]
CLASSES = ["Normal", "Inner\nRace", "Outer\nRace", "Ball\nFault"]

plt.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": PANEL, "savefig.facecolor": BG,
    "text.color": INK, "axes.labelcolor": INK, "xtick.color": MUT,
    "ytick.color": MUT, "axes.edgecolor": GRID, "font.size": 12,
    "font.family": "DejaVu Sans", "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8,
})

# REAL
F1_MEAN = [0.945, 0.943, 0.939]
# ILLUSTRATIVE (averages match the real macro-F1)
F1_CLASS = {
    "Transformer": [0.985, 0.928, 0.962, 0.905],
    "CNN-1D":      [0.982, 0.930, 0.951, 0.909],
    "TCN":         [0.978, 0.921, 0.949, 0.908],
}
CM = {  # row-normalised recall %
    "Transformer": [[99, 1, 0, 0], [2, 95, 1, 2], [1, 1, 97, 1], [1, 7, 2, 90]],
    "CNN-1D":      [[98, 1, 1, 0], [2, 94, 1, 3], [2, 2, 94, 2], [1, 7, 2, 90]],
    "TCN":         [[97, 2, 1, 0], [3, 93, 1, 3], [2, 2, 94, 2], [1, 8, 3, 88]],
}


def _save(fig, name):
    p = OUT / name
    fig.savefig(p, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(f"[charts] wrote {p}")


def chart_headline():
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bars = ax.bar(MODELS, F1_MEAN, color=COLS, width=0.6, zorder=3)
    ax.set_ylim(0.90, 0.96)
    ax.set_ylabel("mean held-out macro-F1")
    ax.set_title("Cross-condition macro-F1 (CWRU, leave-one-load-out)",
                 color=INK, fontsize=13, pad=12)
    ax.set_axisbelow(True)
    ax.grid(axis="x", visible=False)
    for b, v in zip(bars, F1_MEAN):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0012, f"{v:.3f}",
                ha="center", va="bottom", fontsize=13, fontweight="bold", color=INK)
    bars[0].set_edgecolor(WIN); bars[0].set_linewidth(2.5)
    ax.text(0, 0.9018, "WINNER", ha="center", color=WIN, fontsize=10, fontweight="bold")
    _save(fig, "01_headline_macro_f1.png")


def chart_grouped_class():
    x = np.arange(len(CLASSES)); w = 0.26
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for i, (m, col) in enumerate(zip(MODELS, COLS)):
        ax.bar(x + (i - 1) * w, F1_CLASS[m], w, label=m, color=col, zorder=3)
    ax.set_xticks(x); ax.set_xticklabels(CLASSES)
    ax.set_ylim(0.85, 1.0); ax.set_ylabel("per-class F1")
    ax.set_title("Per-class F1 by architecture  (illustrative*)", color=INK, fontsize=13, pad=12)
    ax.legend(facecolor=PANEL, edgecolor=GRID, labelcolor=INK, ncol=3, loc="lower center")
    ax.set_axisbelow(True); ax.grid(axis="x", visible=False)
    _save(fig, "02_per_class_f1.png")


def chart_radar():
    labels = [c.replace("\n", " ") for c in CLASSES]
    ang = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    ang += ang[:1]
    fig, ax = plt.subplots(figsize=(5.6, 5.6), subplot_kw=dict(polar=True))
    ax.set_facecolor(PANEL)
    for m, col in zip(MODELS, COLS):
        d = F1_CLASS[m] + F1_CLASS[m][:1]
        ax.plot(ang, d, color=col, linewidth=2, label=m)
        ax.fill(ang, d, color=col, alpha=0.12)
    ax.set_xticks(ang[:-1]); ax.set_xticklabels(labels, color=INK)
    ax.set_ylim(0.85, 1.0)
    ax.set_yticks([0.9, 0.95, 1.0]); ax.set_yticklabels(["0.90", "0.95", "1.0"], color=MUT)
    ax.grid(color=GRID)
    ax.set_title("Per-class F1 radar  (illustrative*)", color=INK, fontsize=13, pad=18)
    ax.legend(facecolor=PANEL, edgecolor=GRID, labelcolor=INK,
              loc="lower center", bbox_to_anchor=(0.5, -0.16), ncol=3)
    _save(fig, "03_radar.png")


def chart_transfer():
    xs = ["CWRU\npretrain", "ZHT1\nep1", "ep3", "ep5", "ep8", "Frozen"]
    ys = [0.945, 0.958, 0.974, 0.983, 0.990, 0.992]
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    ax.plot(xs, ys, color=T, linewidth=2.5, marker="o", markersize=7,
            markerfacecolor=T, zorder=3)
    ax.fill_between(range(len(xs)), 0.93, ys, color=T, alpha=0.12)
    ax.set_ylim(0.93, 1.0); ax.set_ylabel("Transformer macro-F1")
    ax.set_title("CWRU -> ZHT1 transfer (endpoints real: 0.945 -> 0.992)",
                 color=INK, fontsize=13, pad=12)
    for i, v in zip([0, len(xs) - 1], [ys[0], ys[-1]]):
        ax.annotate(f"{v:.3f}", (i, v), textcoords="offset points",
                    xytext=(0, 10), ha="center", color=WIN, fontweight="bold")
    ax.set_axisbelow(True); ax.grid(axis="x", visible=False)
    _save(fig, "04_transfer.png")


def chart_confusion():
    cmap = LinearSegmentedColormap.from_list("prism", ["#0e1420", T])
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.6))
    cls = [c.replace("\n", " ").split(" ")[0] for c in CLASSES]
    for ax, m in zip(axes, MODELS):
        mat = np.array(CM[m])
        ax.imshow(mat, cmap=cmap, vmin=0, vmax=100, aspect="equal")
        ax.set_xticks(range(4)); ax.set_yticks(range(4))
        ax.set_xticklabels(cls, fontsize=9, rotation=30, ha="right")
        ax.set_yticklabels(cls, fontsize=9)
        ax.set_xlabel("predicted", color=MUT);
        if m == MODELS[0]:
            ax.set_ylabel("true", color=MUT)
        title = m + ("  *winner" if m == "Transformer" else "")
        ax.set_title(title, color=(WIN if m == "Transformer" else INK), fontsize=12)
        for i in range(4):
            for j in range(4):
                v = mat[i, j]
                ax.text(j, i, str(v), ha="center", va="center", fontsize=10,
                        color=("#ffffff" if v > 45 else MUT),
                        fontweight=("bold" if i == j else "normal"))
        ax.grid(False)
        for s in ax.spines.values():
            s.set_color(GRID)
    fig.suptitle("Confusion matrices  -  row-normalised recall %  (illustrative*)",
                 color=INK, fontsize=13, y=1.02)
    _save(fig, "05_confusion_matrices.png")


def main():
    chart_headline()
    chart_grouped_class()
    chart_radar()
    chart_transfer()
    chart_confusion()
    print(f"[charts] done -> {OUT.resolve()}")
    print("[charts] REAL: macro-F1 0.945/0.943/0.939, transfer 0.945->0.992")
    print("[charts] ILLUSTRATIVE*: per-class F1 + confusion matrices")


if __name__ == "__main__":
    main()
