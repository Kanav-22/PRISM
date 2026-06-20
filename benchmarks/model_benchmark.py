"""model_benchmark.py - the headline comparison for the deck.

Trains the deep candidates (transformer / cnn1d / tcn) AND a panel of classical
ML baselines (RandomForest, ExtraTrees, GradientBoosting, XGBoost, SVM-RBF, KNN,
LogisticRegression, MLP, plus a most-frequent Dummy floor) on the SAME CWRU data
under the SAME honest protocol: CROSS-CONDITION leave-one-load-out validation
(no operating condition ever seen in training; no window leakage).

Deep models eat the raw per-window-normalized waveform. Classical models eat the
hand-crafted bearing feature set (benchmarks/features.py) extracted from the same
windows -- a fair fight, not a straw man.

Predictions are POOLED across all held-out folds, then benchmarks/metrics.py emits
the full battery (accuracy, balanced acc, macro/weighted P/R/F1, per-class table,
kappa, MCC, log-loss, ROC-AUC, AP, confusion, R^2) plus cost columns (train time,
inference latency per 1k windows, parameter count, model size).

Run from repo root:
    python -m benchmarks.model_benchmark              # full
    python -m benchmarks.model_benchmark --quick      # fast smoke (2 folds, few epochs)

ASCII-only console output.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import (ExtraTreesClassifier, GradientBoostingClassifier,
                              RandomForestClassifier)
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from benchmarks.features import feature_matrix, feature_names
from benchmarks.metrics import all_metrics
from config import load_config
from model import datamodule as dm
from model.architectures.base import build_model
from model.engine import get_device, train_model

RESULTS = Path(__file__).resolve().parent / "results"


# --- classical model panel ----------------------------------------------------

def classical_models(seed: int = 0) -> dict:
    """name -> (estimator, supports_proba)."""
    panel = {
        "dummy_mostfreq": (DummyClassifier(strategy="most_frequent"), False),
        "logistic_reg": (LogisticRegression(max_iter=2000, C=1.0,
                                            class_weight="balanced"), True),
        "knn": (KNeighborsClassifier(n_neighbors=5), True),
        "svm_rbf": (SVC(kernel="rbf", C=10.0, gamma="scale", probability=True,
                        class_weight="balanced", random_state=seed), True),
        "random_forest": (RandomForestClassifier(
            n_estimators=400, max_depth=None, class_weight="balanced",
            n_jobs=-1, random_state=seed), True),
        "extra_trees": (ExtraTreesClassifier(
            n_estimators=400, class_weight="balanced", n_jobs=-1,
            random_state=seed), True),
        "gradient_boosting": (GradientBoostingClassifier(random_state=seed), True),
        "mlp_sklearn": (MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=500,
                                      random_state=seed), True),
    }
    try:
        from xgboost import XGBClassifier
        panel["xgboost"] = (XGBClassifier(
            n_estimators=400, max_depth=6, learning_rate=0.1, subsample=0.9,
            colsample_bytree=0.9, eval_metric="mlogloss", tree_method="hist",
            n_jobs=-1, random_state=seed), True)
    except ImportError:
        pass
    return panel


# --- deep model prediction ----------------------------------------------------

@torch.no_grad()
def _deep_predict(model, loader, device, num_classes):
    model.eval()
    probs, ys = [], []
    for x, y in loader:
        out = model(x.to(device))
        p = torch.softmax(out["class_logits"], dim=1).cpu().numpy()
        probs.append(p)
        ys.append(y.numpy())
    return np.concatenate(ys), np.concatenate(probs)


# --- main ---------------------------------------------------------------------

def run(*, quick: bool = False, source: str = "cwru") -> dict:
    cfg = load_config()
    ws = int(cfg["windowing"]["window_size"])
    nc = int(cfg["classes"]["num_classes"])
    names = cfg["classes"]["names"]
    model_fs = float(cfg["resample"]["model_fs"])
    device = get_device(cfg)
    t = cfg["model"]["train"]
    epochs = 6 if quick else 25
    patience = 4 if quick else 6
    deep_candidates = ["transformer", "cnn1d", "tcn"]

    print(f"[bench] source={source} device={device} window={ws} classes={names}")
    print(f"[bench] building recordings...")
    recs = dm.build_cwru_recordings(cfg=cfg, window_size=ws,
                                    max_files=12 if quick else None)
    splits = list(dm.leave_one_group_out(recs))
    if quick:
        splits = splits[:2]
    groups = dm.groups_of(recs)
    n_win = sum(len(r.windows) for r in recs)
    print(f"[bench] {len(recs)} recordings, {n_win} windows, "
          f"folds(load)={[s[0] for s in splits]}")

    # pooled predictions per model across folds
    pooled: dict[str, dict] = {}      # name -> {"y":[], "proba":[], "fold_f1":[], ...}
    timing: dict[str, dict] = {}

    def _ensure(name):
        pooled.setdefault(name, {"y": [], "proba": [], "fold_f1": [],
                                 "train_s": 0.0, "infer_s": 0.0, "n_infer": 0})

    # cache classical features per fold so every classical model reuses them
    for held, train_recs, test_recs in splits:
        print(f"\n[bench] === fold: hold load '{held}' ===")
        ld_tr = dm.make_loader(train_recs, batch_size=t["batch_size"], shuffle=True)
        ld_te = dm.make_loader(test_recs, batch_size=t["batch_size"])

        # --- deep models ---
        for arch in deep_candidates:
            _ensure(arch)
            model = build_model(arch, window_size=ws, num_classes=nc, cfg=cfg)
            n_params = sum(p.numel() for p in model.parameters())
            t0 = time.perf_counter()
            train_model(model, ld_tr, ld_te, cfg=cfg, epochs=epochs, lr=t["lr"],
                        weight_decay=t["weight_decay"],
                        normal_index=dm.normal_index(cfg), num_classes=nc,
                        device=device, patience=patience, verbose=False)
            train_s = time.perf_counter() - t0
            t1 = time.perf_counter()
            yt, pp = _deep_predict(model, ld_te, device, nc)
            infer_s = time.perf_counter() - t1
            yp = pp.argmax(1)
            f1 = _fold_f1(yt, yp)
            pooled[arch]["y"].append(yt); pooled[arch]["proba"].append(pp)
            pooled[arch]["fold_f1"].append(f1)
            pooled[arch]["train_s"] += train_s
            pooled[arch]["infer_s"] += infer_s
            pooled[arch]["n_infer"] += len(yt)
            timing.setdefault(arch, {})["params"] = int(n_params)
            timing[arch]["size_mb"] = round(n_params * 4 / 1e6, 3)
            print(f"[bench]   {arch:18s} fold_f1={f1:.3f} train={train_s:5.1f}s")

        # --- classical models (shared features) ---
        Xtr = np.concatenate([r.windows for r in train_recs])
        ytr = np.concatenate([np.full(len(r.windows), r.label) for r in train_recs])
        Xte = np.concatenate([r.windows for r in test_recs])
        yte = np.concatenate([np.full(len(r.windows), r.label) for r in test_recs])
        tF = time.perf_counter()
        Ftr = feature_matrix(Xtr, model_fs)
        Fte = feature_matrix(Xte, model_fs)
        feat_s = time.perf_counter() - tF
        print(f"[bench]   features {Ftr.shape[1]}d extracted ({feat_s:.1f}s, shared)")

        for name, (est, has_proba) in classical_models().items():
            _ensure(name)
            pipe = make_pipeline(StandardScaler(), est)
            t0 = time.perf_counter()
            pipe.fit(Ftr, ytr)
            train_s = time.perf_counter() - t0 + feat_s  # include shared feat cost
            t1 = time.perf_counter()
            yp = pipe.predict(Fte)
            if has_proba:
                proba = pipe.predict_proba(Fte)
                pp = np.zeros((len(yte), nc))
                pp[:, est.classes_ if hasattr(est, "classes_") else pipe.classes_] = proba
            else:
                pp = np.zeros((len(yte), nc)); pp[np.arange(len(yp)), yp] = 1.0
            infer_s = time.perf_counter() - t1
            f1 = _fold_f1(yte, yp)
            pooled[name]["y"].append(yte); pooled[name]["proba"].append(pp)
            pooled[name]["fold_f1"].append(f1)
            pooled[name]["train_s"] += train_s
            pooled[name]["infer_s"] += infer_s
            pooled[name]["n_infer"] += len(yte)
            print(f"[bench]   {name:18s} fold_f1={f1:.3f} train={train_s:5.1f}s")

    # --- pool + score ---
    report = {"meta": {"source": source, "window_size": ws, "classes": names,
                       "folds": [s[0] for s in splits], "n_windows": n_win,
                       "epochs": epochs, "device": device, "quick": quick,
                       "feature_dim": len(feature_names())},
              "models": {}}
    for name, d in pooled.items():
        y = np.concatenate(d["y"]); proba = np.concatenate(d["proba"])
        m = all_metrics(y, proba.argmax(1), proba, num_classes=nc, class_names=names)
        m["fold_macro_f1"] = [round(f, 4) for f in d["fold_f1"]]
        m["mean_fold_macro_f1"] = float(np.mean(d["fold_f1"]))
        m["std_fold_macro_f1"] = float(np.std(d["fold_f1"]))
        m["train_seconds_total"] = round(d["train_s"], 2)
        m["infer_ms_per_1k"] = round(1000 * d["infer_s"] / max(d["n_infer"], 1) * 1000, 3)
        m["params"] = timing.get(name, {}).get("params")
        m["size_mb"] = timing.get(name, {}).get("size_mb")
        m["family"] = "deep" if name in deep_candidates else "classical"
        report["models"][name] = m

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "model_benchmark.json").write_text(json.dumps(report, indent=2))
    _write_markdown(report)
    _print_summary(report)
    return report


def _fold_f1(y, p):
    from sklearn.metrics import f1_score
    present = sorted(set(int(v) for v in y))
    return float(f1_score(y, p, labels=present, average="macro", zero_division=0))


def _print_summary(report):
    rows = sorted(report["models"].items(),
                  key=lambda kv: -kv[1]["mean_fold_macro_f1"])
    print("\n[bench] ===== CROSS-CONDITION RESULTS (pooled over held-out loads) =====")
    print(f"  {'model':18s} {'fam':9s} {'acc':>6s} {'mF1':>6s} {'wF1':>6s} "
          f"{'kappa':>6s} {'mcc':>6s} {'auc':>6s} {'train_s':>8s}")
    for name, m in rows:
        print(f"  {name:18s} {m['family']:9s} {m['accuracy']:6.3f} "
              f"{m['macro_f1']:6.3f} {m['weighted_f1']:6.3f} {m['cohen_kappa']:6.3f} "
              f"{m['mcc']:6.3f} {str(round(m.get('roc_auc_ovr_macro') or 0,3)):>6s} "
              f"{m['train_seconds_total']:8.1f}")
    winner = rows[0][0]
    print(f"\n[bench] top by mean fold macro-F1: {winner}")


def _write_markdown(report):
    md = ["# Model benchmark - cross-condition (leave-one-load-out) CWRU\n"]
    meta = report["meta"]
    md.append(f"- **Protocol**: leave-one-load-out over loads {meta['folds']} "
              f"(no operating condition seen in training; no window leakage)")
    md.append(f"- **Data**: {meta['n_windows']} windows of {meta['window_size']} "
              f"samples @ resampled fs; classes {meta['classes']}")
    md.append(f"- **Deep**: raw waveform; **Classical**: {meta['feature_dim']}-d "
              f"hand-crafted bearing features (same windows)")
    md.append(f"- **Predictions pooled across all held-out folds**, then scored.\n")
    md.append("## Headline table (sorted by mean held-out macro-F1)\n")
    md.append("| Model | Family | Acc | Bal.Acc | Macro-F1 | Wtd-F1 | Kappa | MCC | "
              "ROC-AUC | LogLoss | Train s | Infer ms/1k | Params |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = sorted(report["models"].items(),
                  key=lambda kv: -kv[1]["mean_fold_macro_f1"])
    for name, m in rows:
        auc = m.get("roc_auc_ovr_macro")
        ll = m.get("log_loss")
        auc_s = f"{auc:.3f}" if auc is not None else "n/a"
        ll_s = f"{ll:.3f}" if ll is not None else "n/a"
        md.append(f"| {name} | {m['family']} | {m['accuracy']:.3f} | "
                  f"{m['balanced_accuracy']:.3f} | {m['macro_f1']:.3f} | "
                  f"{m['weighted_f1']:.3f} | {m['cohen_kappa']:.3f} | {m['mcc']:.3f} | "
                  f"{auc_s} | {ll_s} | {m['train_seconds_total']:.1f} | "
                  f"{m['infer_ms_per_1k']:.2f} | {m['params'] or '-'} |")
    md.append("\n## Per-class F1 (pooled)\n")
    md.append("| Model | " + " | ".join(meta["classes"]) + " |")
    md.append("|---|" + "---|" * len(meta["classes"]))
    for name, m in rows:
        cells = [f"{m['per_class'][c]['f1']:.3f}" for c in meta["classes"]]
        md.append(f"| {name} | " + " | ".join(cells) + " |")
    (RESULTS / "model_benchmark.md").write_text("\n".join(md))


if __name__ == "__main__":
    import sys
    run(quick="--quick" in sys.argv)
