"""make_charts.py - render deck-ready PNG charts from benchmarks/results/*.json.

ASCII-only console output. No seaborn; matplotlib + a fixed palette so charts
look consistent. Run after model_benchmark/rag_eval/xai_eval/physics_eval/
website_eval have all produced their JSON outputs.

Run:  python -m benchmarks.make_charts
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"
CHARTS = RESULTS / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#444444",
    "axes.labelcolor": "#222222",
    "text.color": "#222222",
    "xtick.color": "#222222",
    "ytick.color": "#222222",
    "axes.grid": True,
    "grid.color": "#dddddd",
    "grid.linewidth": 0.6,
    "font.size": 10,
})

TRANSFORMER_COLOR = "#d62728"
DEEP_COLOR = "#1f77b4"
CLASSICAL_COLOR = "#7f7f7f"
ACCENT = "#2ca02c"

MODEL_ORDER = ["transformer", "cnn1d", "tcn", "xgboost", "extra_trees",
               "random_forest", "gradient_boosting", "mlp_sklearn", "svm_rbf",
               "logistic_reg", "knn", "dummy_mostfreq"]


def _load(name):
    return json.loads((RESULTS / name).read_text())


def _bar_color(model):
    if model == "transformer":
        return TRANSFORMER_COLOR
    fam = MODEL_BENCH["models"][model]["family"]
    return DEEP_COLOR if fam == "deep" else CLASSICAL_COLOR


def chart_model_metric_bars():
    metrics = [("accuracy", "Accuracy"), ("macro_f1", "Macro-F1"),
               ("roc_auc_ovr_macro", "ROC-AUC (macro)"), ("mcc", "MCC")]
    models = [m for m in MODEL_ORDER if m in MODEL_BENCH["models"] and m != "dummy_mostfreq"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    for ax, (key, title) in zip(axes.flat, metrics):
        vals = [MODEL_BENCH["models"][m].get(key) or 0 for m in models]
        colors = [_bar_color(m) for m in models]
        ax.bar(range(len(models)), vals, color=colors)
        ax.set_xticks(range(len(models)))
        ax.set_xticklabels(models, rotation=45, ha="right", fontsize=8)
        ax.set_title(title)
        ax.set_ylim(min(0.6, min(vals) - 0.05), 1.02)
        for i, v in enumerate(vals):
            ax.text(i, v + 0.005, f"{v:.3f}", ha="center", fontsize=7)
    fig.suptitle("Model comparison: accuracy / macro-F1 / ROC-AUC / MCC (pooled cross-condition CWRU)",
                 fontsize=12, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(CHARTS / "model_metric_bars.png", dpi=160)
    plt.close(fig)


def chart_calibration():
    models = [m for m in MODEL_ORDER if m in MODEL_BENCH["models"] and m != "dummy_mostfreq"]
    vals = [MODEL_BENCH["models"][m]["log_loss"] for m in models]
    order = np.argsort(vals)
    models = [models[i] for i in order]
    vals = [vals[i] for i in order]
    colors = [_bar_color(m) for m in models]
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(range(len(models)), vals, color=colors)
    ax.set_yticks(range(len(models)))
    ax.set_yticklabels(models)
    ax.invert_yaxis()
    ax.set_xlabel("Log-loss (lower = better calibrated)")
    ax.set_title("Probability calibration: transformer is the sole leader\n"
                 "(this is the metric the fusion gate consumes as a reliability signal)",
                 fontsize=11, fontweight="bold")
    for i, v in enumerate(vals):
        ax.text(v + 0.003, i, f"{v:.3f}", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "model_calibration_logloss.png", dpi=160)
    plt.close(fig)


def chart_fold_macro_f1():
    models = ["transformer", "cnn1d", "tcn", "random_forest", "extra_trees", "xgboost"]
    folds = MODEL_BENCH["meta"]["folds"]
    fig, ax = plt.subplots(figsize=(10, 6))
    for m in models:
        f1s = MODEL_BENCH["models"][m]["fold_macro_f1"]
        ax.plot(folds, f1s, marker="o",
                color=TRANSFORMER_COLOR if m == "transformer" else None,
                linewidth=2.5 if m == "transformer" else 1.4,
                label=m)
    ax.set_xlabel("Held-out load condition (leave-one-load-out fold)")
    ax.set_ylabel("Macro-F1 on held-out load")
    ax.set_title("Cross-condition generalization per fold\n"
                 "(transformer is more volatile fold-to-fold; load '0' is its weak point)",
                 fontsize=11, fontweight="bold")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "model_fold_macro_f1.png", dpi=160)
    plt.close(fig)


def _plot_confusion(ax, cm, classes, title):
    cm = np.array(cm, dtype=float)
    cm_norm = cm / cm.sum(axis=1, keepdims=True).clip(min=1)
    im = ax.imshow(cm_norm, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(classes)))
    ax.set_yticks(range(len(classes)))
    ax.set_xticklabels(classes, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(classes, fontsize=8)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title(title, fontsize=10)
    for i in range(len(classes)):
        for j in range(len(classes)):
            v = int(cm[i, j])
            ax.text(j, i, str(v), ha="center", va="center",
                    color="white" if cm_norm[i, j] > 0.5 else "black", fontsize=9)
    return im


def chart_confusion_matrices():
    classes = MODEL_BENCH["meta"]["classes"]
    models = ["transformer", "cnn1d", "random_forest"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for ax, m in zip(axes, models):
        _plot_confusion(ax, MODEL_BENCH["models"][m]["confusion"], classes,
                        f"{m}  (acc={MODEL_BENCH['models'][m]['accuracy']:.3f})")
    fig.suptitle("Confusion matrices: pooled cross-condition CWRU holdout", fontsize=12, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "model_confusion_matrices.png", dpi=160)
    plt.close(fig)


def chart_physics_confusion():
    classes = ["normal", "inner_race", "outer_race", "ball_fault"]
    fig, ax = plt.subplots(figsize=(6, 5.5))
    _plot_confusion(ax, PHYSICS["aggregate"]["confusion"], classes,
                    f"Physics expert (acc={PHYSICS['aggregate']['accuracy']:.2f})\n"
                    "misses ALL ball faults (BSF intermittent) -> argument for 3-expert fusion")
    fig.tight_layout()
    fig.savefig(CHARTS / "physics_confusion_matrix.png", dpi=160)
    plt.close(fig)


def chart_physics_detection():
    agg = PHYSICS["aggregate"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    ax = axes[0]
    labels = ["Sensitivity\n(catches real faults)", "Specificity\n(no false alarms)"]
    vals = [agg["detection_sensitivity"], agg["detection_specificity"]]
    ax.bar(labels, vals, color=[ACCENT, TRANSFORMER_COLOR])
    ax.set_ylim(0, 1.05)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center", fontweight="bold")
    ax.set_title("Physics expert: fault detection")
    ax2 = axes[1]
    errs = [r["loc_err_hz"] for r in PHYSICS["per_recording"] if r.get("loc_err_hz") is not None]
    ax2.hist(errs, bins=15, color=DEEP_COLOR, edgecolor="white")
    ax2.axvline(agg["mean_localization_error_hz"], color=TRANSFORMER_COLOR, linestyle="--",
                label=f"mean={agg['mean_localization_error_hz']:.2f} Hz")
    ax2.set_xlabel("Fault-frequency localization error (Hz)")
    ax2.set_ylabel("count")
    ax2.set_title("Physics localization error vs geometry-predicted frequency")
    ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "physics_detection_localization.png", dpi=160)
    plt.close(fig)


def chart_rag_metrics():
    agg = RAG["aggregate"]
    labels = ["Hit-rate@4", "Precision@4", "Recall@4", "MRR", "nDCG@4",
              "Citation\ncoverage", "Context\nrelevance"]
    vals = [agg["hit_rate_at_k"], agg["precision_at_k"], agg["recall_at_k"],
            agg["mrr"], agg["ndcg_at_k"], agg["citation_coverage"], agg["context_relevance"]]
    colors = [DEEP_COLOR] * 5 + [ACCENT, ACCENT]
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.bar(labels, vals, color=colors)
    ax.set_ylim(0, 1.08)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center", fontsize=9, fontweight="bold")
    ax.set_title(f"RAG advisor retrieval quality (n={agg['n_queries']} queries, k=4)\n"
                 f"0 hallucinated sources, {agg['index']['chunks']} chunks indexed",
                 fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS / "rag_metrics.png", dpi=160)
    plt.close(fig)


def chart_xai_metrics():
    agg = XAI["aggregate"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    ax = axes[0]
    labels = ["Comprehensiveness", "Sufficiency", "Deletion-AUC\n(ordered)",
              "Deletion-AUC\n(random)", "Stability\n(Spearman)", "Sparsity\n(top-k mass)"]
    vals = [agg["comprehensiveness"], agg["sufficiency"], agg["deletion_auc_ordered"],
            agg["deletion_auc_random"], agg["stability_spearman"], agg["sparsity_topk_mass"]]
    colors = [DEEP_COLOR, DEEP_COLOR, TRANSFORMER_COLOR, CLASSICAL_COLOR, ACCENT, ACCENT]
    ax.bar(labels, vals, color=colors)
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
    ax.set_ylim(min(0, min(vals) - 0.05), 1.05)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center", fontsize=8)
    ax.set_title("XAI faithfulness metrics\n(faithfulness gap = ordered vs random deletion-AUC)", fontsize=10)

    ax2 = axes[1]
    freqs = [r["mean_top_freq_hz"] for r in XAI["per_recording"]]
    classes = [r["true_class"] for r in XAI["per_recording"]]
    uniq = sorted(set(classes))
    cmap = {c: plt.cm.tab10(i) for i, c in enumerate(uniq)}
    for c in uniq:
        xs = [i for i, cc in enumerate(classes) if cc == c]
        ys = [freqs[i] for i in xs]
        ax2.scatter(xs, ys, label=c, color=cmap[c], s=60)
    ax2.axhspan(2500, 5000, color=ACCENT, alpha=0.08)
    ax2.set_ylabel("Mean attributed frequency (Hz)")
    ax2.set_xlabel("evaluated recording index")
    ax2.set_title("Where the model 'looks': attends 2-5 kHz impact-resonance band\n(physically correct)", fontsize=10)
    ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "xai_metrics.png", dpi=160)
    plt.close(fig)


def chart_website_payload():
    s = WEBSITE["summary"]
    payload = WEBSITE["payload"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    ax = axes[0]
    types = list(payload.keys())
    raw_kb = [payload[t]["raw_bytes"] / 1024 for t in types]
    gz_kb = [payload[t]["gzip_bytes"] / 1024 for t in types]
    x = np.arange(len(types))
    ax.bar(x - 0.2, raw_kb, width=0.4, label="raw KB", color=CLASSICAL_COLOR)
    ax.bar(x + 0.2, gz_kb, width=0.4, label="gzip KB", color=DEEP_COLOR)
    ax.set_xticks(x)
    ax.set_xticklabels(types)
    ax.set_title(f"Total payload: {s['total_raw_kb']} KB raw / {s['total_gzip_kb']} KB gzip\n"
                 f"0 runtime JS dependencies, 0 third-party JS CDN", fontsize=10)
    ax.legend(fontsize=8)
    for i, v in enumerate(gz_kb):
        ax.text(i + 0.2, v + 1, f"{v:.0f}", ha="center", fontsize=8)

    ax2 = axes[1]
    labels = ["Build\nsystem", "Runtime JS\ndeps", "3rd-party\nJS CDN", "Own chart\nlib (LOC)"]
    text_vals = [s["build_system"], str(s["runtime_js_dependencies"]),
                 str(s["third_party_js_cdn"]), str(s["own_chart_library_loc"])]
    ax2.axis("off")
    ax2.set_title("Zero-build static site facts", fontsize=10)
    for i, (l, v) in enumerate(zip(labels, text_vals)):
        ax2.text(0.05, 0.85 - i * 0.22, l, fontsize=10, fontweight="bold")
        ax2.text(0.55, 0.85 - i * 0.22, v, fontsize=11, color=TRANSFORMER_COLOR)
    fig.tight_layout()
    fig.savefig(CHARTS / "website_payload.png", dpi=160)
    plt.close(fig)


def main():
    global MODEL_BENCH, RAG, XAI, PHYSICS, WEBSITE
    MODEL_BENCH = _load("model_benchmark.json")
    RAG = _load("rag_eval.json")
    XAI = _load("xai_eval.json")
    PHYSICS = _load("physics_eval.json")
    WEBSITE = _load("website_eval.json")

    chart_model_metric_bars()
    chart_calibration()
    chart_fold_macro_f1()
    chart_confusion_matrices()
    chart_physics_confusion()
    chart_physics_detection()
    chart_rag_metrics()
    chart_xai_metrics()
    chart_website_payload()

    out = sorted(p.name for p in CHARTS.glob("*.png"))
    print("[charts] wrote", len(out), "PNGs to", CHARTS)
    for n in out:
        print("  -", n)


if __name__ == "__main__":
    main()
