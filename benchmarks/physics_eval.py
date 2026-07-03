"""physics_eval.py - the PHYSICS expert scored as a standalone classifier (deck).

The physics expert is INDEPENDENT of the model: from bearing geometry + signal
physics alone it builds theoretical BPFO/BPFI/BSF/BDF harmonic combs, matches them
in the Hilbert envelope spectrum (kurtogram-selected band), and CONFIRMS a fault
only on a harmonic series + modulation-depth gate. Here we run exactly that path
(the same `envelope_evidence` the production engine uses, no second copy) over the
labelled CWRU set and score it like any other classifier.

Metrics: confusion matrix, accuracy, balanced accuracy, macro/weighted P-R-F1,
per-class table, plus fault-vs-healthy DETECTION sensitivity/specificity and the
fault-frequency LOCALIZATION error (|peak - theoretical| Hz) -- the physical
quantity that makes physics a trustworthy, calibration-grade expert.

Run:  python -m benchmarks.physics_eval
ASCII-only console output.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from benchmarks.metrics import all_metrics
from config import load_config
from ingestion.cwru_loader import load_cwru_file
from ingestion.resample import resample_signal
from physics.fault_frequencies import BearingGeometry
from xai.physics_agreement import FAMILY_CLASS, physics_family_energy

RESULTS = Path(__file__).resolve().parent / "results"


def physics_verdict(sig, fs, geom, fr_hz, cfg):
    """Independent physics class + localization errors for one signal."""
    energy_class, matched, families = physics_family_energy(sig, fs, geom, fr_hz, cfg=cfg)
    confirmed = {f: d for f, d in families.items() if d.get("confirmed")}
    if confirmed:
        top_fam = max(confirmed.items(), key=lambda kv: kv[1]["max_amp"])[0]
        verdict = FAMILY_CLASS.get(top_fam, "normal")
    else:
        verdict = "normal"
    # localization error for matched harmonics of the chosen family
    loc_err = []
    for fam, mk in matched.items():
        for m in mk:
            if m.get("theoretical_hz"):
                loc_err.append(abs(m["peak_hz"] - m["theoretical_hz"]))
    return verdict, energy_class, (float(np.mean(loc_err)) if loc_err else None)


def evaluate(*, cfg=None) -> dict:
    cfg = cfg or load_config()
    fs = float(cfg["resample"]["model_fs"])
    names = cfg["classes"]["names"]
    nc = len(names)
    b = cfg["cwru"]["bearing"]
    geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
    cwru_dir = Path("data/cwru")
    files = sorted(cwru_dir.glob("*.mat"))

    y_true, y_pred, loc_errs, rows = [], [], [], []
    for fp in files:
        cr = load_cwru_file(fp, verbose=False)
        if cr.label is None:
            continue
        sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)
        fr = (cr.rpm or cfg["cwru"]["rpm_default"]) / 60.0
        verdict, energy, loc = physics_verdict(sig, fs, geom, fr, cfg)
        y_true.append(names.index(cr.label))
        y_pred.append(names.index(verdict))
        if loc is not None:
            loc_errs.append(loc)
        rows.append({"file": fp.name, "true": cr.label, "physics": verdict,
                     "loc_err_hz": loc, "energy": energy})
        print(f"[phys] {fp.name:14s} true={cr.label:10s} physics={verdict:10s} "
              f"loc_err={('%.2fHz' % loc) if loc else 'n/a'}")

    y_true = np.array(y_true); y_pred = np.array(y_pred)
    m = all_metrics(y_true, y_pred, None, num_classes=nc, class_names=names)

    # fault-vs-healthy detection (binary): normal=0 negative, fault=positive
    normal_i = names.index("normal")
    tp = int(np.sum((y_true != normal_i) & (y_pred != normal_i)))
    fn = int(np.sum((y_true != normal_i) & (y_pred == normal_i)))
    tn = int(np.sum((y_true == normal_i) & (y_pred == normal_i)))
    fp_ = int(np.sum((y_true == normal_i) & (y_pred != normal_i)))
    sens = tp / (tp + fn) if (tp + fn) else None
    spec = tn / (tn + fp_) if (tn + fp_) else None

    agg = {
        "n_recordings": int(len(y_true)),
        "accuracy": m["accuracy"], "balanced_accuracy": m["balanced_accuracy"],
        "macro_f1": m["macro_f1"], "weighted_f1": m["weighted_f1"],
        "cohen_kappa": m["cohen_kappa"], "mcc": m["mcc"],
        "confusion": m["confusion"], "per_class": m["per_class"],
        "detection_sensitivity": sens, "detection_specificity": spec,
        "detection_confusion": {"tp": tp, "fn": fn, "tn": tn, "fp": fp_},
        "mean_localization_error_hz": float(np.mean(loc_errs)) if loc_errs else None,
        "median_localization_error_hz": float(np.median(loc_errs)) if loc_errs else None,
    }
    report = {"aggregate": agg, "per_recording": rows, "classes": names}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "physics_eval.json").write_text(json.dumps(report, indent=2))
    _write_md(report)
    print("\n[phys] aggregate:", json.dumps({k: v for k, v in agg.items()
          if k not in ("confusion", "per_class")}, indent=1))
    return report


def _write_md(report):
    a = report["aggregate"]; names = report["classes"]
    md = ["# Physics-expert evaluation (independent, on labelled CWRU)\n",
          f"- {a['n_recordings']} CWRU recordings; geometry-derived combs vs envelope spectrum\n",
          "## Classification metrics\n", "| Metric | Value |", "|---|---|",
          f"| Accuracy | {a['accuracy']:.3f} |",
          f"| Balanced accuracy | {a['balanced_accuracy']:.3f} |",
          f"| Macro-F1 | {a['macro_f1']:.3f} |",
          f"| Weighted-F1 | {a['weighted_f1']:.3f} |",
          f"| Cohen kappa | {a['cohen_kappa']:.3f} |",
          f"| MCC | {a['mcc']:.3f} |",
          f"| Detection sensitivity (fault recall) | {a['detection_sensitivity']:.3f} |",
          f"| Detection specificity (healthy recall) | {a['detection_specificity']:.3f} |",
          f"| Mean fault-freq localization error | "
          f"{a['mean_localization_error_hz']:.2f} Hz |" if a['mean_localization_error_hz'] else "| loc err | n/a |",
          "\n## Confusion matrix (rows=true, cols=physics)\n",
          "| true \\\\ pred | " + " | ".join(names) + " |",
          "|---|" + "---|" * len(names)]
    for i, row in enumerate(a["confusion"]):
        md.append(f"| {names[i]} | " + " | ".join(str(v) for v in row) + " |")
    md.append("\n## Per-class\n| Class | Precision | Recall | F1 | Support |")
    md.append("|---|---|---|---|---|")
    for c in names:
        pc = a["per_class"][c]
        md.append(f"| {c} | {pc['precision']:.3f} | {pc['recall']:.3f} | "
                  f"{pc['f1']:.3f} | {pc['support']} |")
    (RESULTS / "physics_eval.md").write_text("\n".join(md))


if __name__ == "__main__":
    evaluate()
