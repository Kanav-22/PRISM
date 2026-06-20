"""metrics.py - one place that computes EVERY classification metric we report.

Given pooled (y_true, y_pred, y_proba) across the cross-condition folds, emit the
full battery so the deck has it all:
  accuracy, balanced accuracy, macro/weighted precision-recall-F1, per-class
  precision/recall/F1/support, Cohen's kappa, Matthews corr coef, log loss,
  ROC-AUC (one-vs-rest macro & weighted), average precision, top-1 confusion
  matrix, and -- because it was explicitly requested -- an R^2 computed on the
  label encoding (flagged NON-STANDARD for classification; reported for parity
  with the regression-style ask, not as a primary score).

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (accuracy_score, average_precision_score,
                             balanced_accuracy_score, cohen_kappa_score,
                             confusion_matrix, f1_score, log_loss,
                             matthews_corrcoef, precision_recall_fscore_support,
                             r2_score, roc_auc_score, top_k_accuracy_score)


def all_metrics(y_true, y_pred, y_proba, *, num_classes: int,
                class_names: list[str]) -> dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    y_proba = np.asarray(y_proba) if y_proba is not None else None
    labels = list(range(num_classes))
    present = sorted(set(int(v) for v in y_true))

    pr, rc, f1, sup = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average=None, zero_division=0)
    out = {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=present,
                                   average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, labels=present,
                                      average="weighted", zero_division=0)),
        "macro_precision": float(precision_recall_fscore_support(
            y_true, y_pred, labels=present, average="macro", zero_division=0)[0]),
        "macro_recall": float(precision_recall_fscore_support(
            y_true, y_pred, labels=present, average="macro", zero_division=0)[1]),
        "cohen_kappa": float(cohen_kappa_score(y_true, y_pred)),
        "mcc": float(matthews_corrcoef(y_true, y_pred)),
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "per_class": {
            class_names[i]: {"precision": float(pr[i]), "recall": float(rc[i]),
                             "f1": float(f1[i]), "support": int(sup[i])}
            for i in range(num_classes)
        },
        # NON-STANDARD for classification; reported because R^2 was requested.
        "r2_on_label_encoding": float(r2_score(y_true, y_pred)),
    }

    if y_proba is not None and y_proba.ndim == 2 and y_proba.shape[1] == num_classes:
        try:
            out["log_loss"] = float(log_loss(y_true, y_proba, labels=labels))
        except ValueError:
            out["log_loss"] = None
        try:
            out["top2_accuracy"] = float(top_k_accuracy_score(
                y_true, y_proba, k=2, labels=labels))
        except ValueError:
            out["top2_accuracy"] = None
        # ROC-AUC / AP need >=2 classes present in y_true
        if len(present) >= 2:
            yp = y_proba[:, present]
            yp = yp / yp.sum(axis=1, keepdims=True).clip(1e-12)
            try:
                out["roc_auc_ovr_macro"] = float(roc_auc_score(
                    y_true, yp, multi_class="ovr", average="macro", labels=present))
                out["roc_auc_ovr_weighted"] = float(roc_auc_score(
                    y_true, yp, multi_class="ovr", average="weighted", labels=present))
            except ValueError:
                out["roc_auc_ovr_macro"] = None
                out["roc_auc_ovr_weighted"] = None
            # macro average precision (one-vs-rest)
            try:
                Y = np.zeros((len(y_true), len(present)))
                for j, c in enumerate(present):
                    Y[:, j] = (y_true == c).astype(int)
                out["avg_precision_macro"] = float(average_precision_score(
                    Y, yp, average="macro"))
            except ValueError:
                out["avg_precision_macro"] = None
    return out
