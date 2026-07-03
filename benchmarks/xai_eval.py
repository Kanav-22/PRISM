"""xai_eval.py - quantitative faithfulness metrics for the XAI layer (deck-ready).

An explanation is only worth showing if it is FAITHFUL (reflects what the model
actually uses), STABLE (does not flip under tiny input noise), SPARSE (points at a
few bands, not everything), and -- here -- PHYSICALLY CORRECT (the model attends to
the impact-excited resonance and agrees with independent physics). We measure all
four on the CWRU-pretrained transformer over labelled CWRU recordings.

Metrics:
  - physics_agreement_rate : model class vs INDEPENDENT geometry-physics (headline)
  - comprehensiveness      : prob drop when the top-k important bands are removed
                             (high = those bands really mattered)
  - sufficiency            : prob drop when ONLY the top-k bands are kept
                             (low = the top bands are enough)
  - deletion_auc_ordered vs _random : area under the prob-vs-bands-removed curve;
                             ordered << random means importance ranking is faithful
  - stability_spearman     : rank correlation of band importance under small noise
  - sparsity_topk_mass     : fraction of total importance in the top-k bands
  - mean_top_freq_hz       : where the model looks (expect the resonance band)

Run:  python -m benchmarks.xai_eval
ASCII-only console output.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from config import load_config
from ingestion.cwru_loader import load_cwru_file
from ingestion.resample import resample_signal
from physics.fault_frequencies import BearingGeometry
from xai.attribution import (band_edges, frequency_importance, load_model,
                             normalize_window, predict_probs)
from xai.physics_agreement import check_agreement

RESULTS = Path(__file__).resolve().parent / "results"

# representative CWRU files across all four classes at two loads
EVAL_FILES = [
    "Normal_0.mat", "Normal_1.mat",
    "IR007_0.mat", "IR014_1.mat", "IR021_0.mat",
    "OR007@6_0.mat", "OR014@6_1.mat", "OR021@6_0.mat",
    "B007_0.mat", "B014_1.mat", "B021_0.mat",
]


def _occlude_topk(model, x, fs, centers, idx, order, k, base, ci, device, keep=False):
    """Remove (keep=False) or keep-only (keep=True) the top-k important bands and
    return the predicted-class probability."""
    X = np.fft.rfft(x)
    Xb = X.copy()
    topk = set(order[:k])
    if keep:
        mask_bands = [b for b in range(len(centers)) if b not in topk]
    else:
        mask_bands = list(topk)
    for b in mask_bands:
        Xb[idx[b]] = 0.0
    xb = np.fft.irfft(Xb, n=len(x))
    return float(predict_probs(model, normalize_window(xb), device)[ci])


def _deletion_auc(model, x, fs, idx, order, ci, device, base):
    """Progressively zero bands in `order`; return AUC of P(class) vs fraction
    removed (lower AUC = faster collapse = more faithful ordering)."""
    X = np.fft.rfft(x)
    Xb = X.copy()
    probs = [base]
    for b in order:
        Xb[idx[b]] = 0.0
        xb = np.fft.irfft(Xb, n=len(x))
        probs.append(float(predict_probs(model, normalize_window(xb), device)[ci]))
    return float(np.trapz(probs, dx=1.0 / (len(probs) - 1)))


def evaluate(*, cfg=None, ckpt=None) -> dict:
    cfg = cfg or load_config()
    ckpt = ckpt or "model/saved/pretrain_best.pt"
    model, ck, dev = load_model(ckpt, cfg=cfg)
    ws = ck["window_size"]
    fs = float(cfg["resample"]["model_fs"])
    nb = int(cfg["xai"]["occlusion_bands"])
    fmax = float(cfg["xai"]["occlusion_fmax_hz"])
    k = 6
    b = cfg["cwru"]["bearing"]
    geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
    rng = np.random.default_rng(0)
    cwru_dir = Path("data/cwru")

    rows = []
    for fn in EVAL_FILES:
        fp = cwru_dir / fn
        if not fp.exists():
            continue
        cr = load_cwru_file(fp, verbose=False)
        sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)
        fr = (cr.rpm or cfg["cwru"]["rpm_default"]) / 60.0

        # physics agreement (independent geometry physics vs model class)
        rep = check_agreement(model, sig, fs, window_size=ws, geom=geom,
                              fr_hz=fr, cfg=cfg, device=dev)

        # one representative central window for faithfulness metrics
        win = sig[len(sig) // 2: len(sig) // 2 + ws].astype(np.float32)
        centers, imp, ci, base_probs = frequency_importance(
            model, win, fs=fs, n_bands=nb, fmax=fmax, device=dev)
        base = float(base_probs[ci])
        _, idx = band_edges(ws, fs, nb, fmax)
        order = list(np.argsort(imp)[::-1])
        rand_order = list(rng.permutation(nb))

        comp = base - _occlude_topk(model, win, fs, centers, idx, order, k, base, ci, dev, keep=False)
        suff = base - _occlude_topk(model, win, fs, centers, idx, order, k, base, ci, dev, keep=True)
        auc_ord = _deletion_auc(model, win, fs, idx, order, ci, dev, base)
        auc_rnd = _deletion_auc(model, win, fs, idx, rand_order, ci, dev, base)

        # stability: importance under small gaussian noise (SNR ~ 40 dB)
        noise = rng.standard_normal(ws).astype(np.float32) * (win.std() * 0.01)
        _, imp2, _, _ = frequency_importance(model, win + noise, fs=fs, class_idx=ci,
                                             n_bands=nb, fmax=fmax, device=dev)
        rho = spearmanr(imp, imp2).statistic if imp.max() > 0 and imp2.max() > 0 else 0.0

        # sparsity: share of total importance in top-k bands
        tot = float(imp.sum())
        topk_mass = float(np.sort(imp)[::-1][:k].sum() / tot) if tot > 0 else 0.0
        mean_top = float(np.mean([f for f, _ in rep["model_top_freqs"]])) if rep["model_top_freqs"] else None

        rows.append({
            "file": fn, "true_class": cr.label, "pred": rep["predicted"],
            "physics_family": rep["physics_family"], "agree": rep["agree"],
            "confidence": rep["confidence"],
            "comprehensiveness": comp, "sufficiency": suff,
            "deletion_auc_ordered": auc_ord, "deletion_auc_random": auc_rnd,
            "stability_spearman": float(rho), "sparsity_topk_mass": topk_mass,
            "mean_top_freq_hz": mean_top,
        })
        print(f"[xai] {fn:14s} true={cr.label:10s} pred={rep['predicted']:10s} "
              f"agree={rep['agree']} comp={comp:.3f} suff={suff:.3f} "
              f"delAUC ord={auc_ord:.3f}/rnd={auc_rnd:.3f} stab={rho:.2f}")

    def _m(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return float(np.mean(vals)) if vals else None

    agg = {
        "n_recordings": len(rows),
        "model_accuracy_on_eval": float(np.mean([r["pred"] == r["true_class"] for r in rows])),
        "physics_agreement_rate": float(np.mean([r["agree"] for r in rows])),
        "mean_confidence": _m("confidence"),
        "comprehensiveness": _m("comprehensiveness"),
        "sufficiency": _m("sufficiency"),
        "deletion_auc_ordered": _m("deletion_auc_ordered"),
        "deletion_auc_random": _m("deletion_auc_random"),
        "faithfulness_gap": (_m("deletion_auc_random") - _m("deletion_auc_ordered")),
        "stability_spearman": _m("stability_spearman"),
        "sparsity_topk_mass": _m("sparsity_topk_mass"),
        "mean_top_freq_hz": _m("mean_top_freq_hz"),
        "topk": k, "occlusion_bands": nb,
    }
    report = {"aggregate": agg, "per_recording": rows}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "xai_eval.json").write_text(json.dumps(report, indent=2))
    _write_md(report)
    print("\n[xai] aggregate:", json.dumps(agg, indent=1))
    return report


def _write_md(report):
    a = report["aggregate"]
    md = ["# XAI faithfulness evaluation (CWRU-pretrained transformer)\n",
          f"- {a['n_recordings']} labelled CWRU recordings; occlusion bands={a['occlusion_bands']}, top-k={a['topk']}\n",
          "## Aggregate metrics\n", "| Metric | Value | Reading |", "|---|---|---|",
          f"| Model accuracy (eval set) | {a['model_accuracy_on_eval']:.3f} | sanity |",
          f"| **Physics-agreement rate** | {a['physics_agreement_rate']:.3f} | model class vs independent geometry physics |",
          f"| Comprehensiveness | {a['comprehensiveness']:.3f} | prob drop when top-k bands removed (higher=better) |",
          f"| Sufficiency | {a['sufficiency']:.3f} | prob drop keeping only top-k (lower=better) |",
          f"| Deletion AUC (ordered) | {a['deletion_auc_ordered']:.3f} | lower=faithful |",
          f"| Deletion AUC (random) | {a['deletion_auc_random']:.3f} | baseline |",
          f"| Faithfulness gap (random-ordered) | {a['faithfulness_gap']:.3f} | >0 = ranking is faithful |",
          f"| Stability (Spearman under noise) | {a['stability_spearman']:.3f} | 1.0=identical explanation |",
          f"| Sparsity (top-k importance mass) | {a['sparsity_topk_mass']:.3f} | concentrated attribution |",
          f"| Mean top attended freq | {a['mean_top_freq_hz']:.0f} Hz | impact-excited resonance band |",
          "\n## Per-recording\n",
          "| File | True | Pred | Physics | Agree | Comp | Suff | delAUC ord/rnd | Stab |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in report["per_recording"]:
        md.append(f"| {r['file']} | {r['true_class']} | {r['pred']} | "
                  f"{r['physics_family']} | {r['agree']} | {r['comprehensiveness']:.3f} | "
                  f"{r['sufficiency']:.3f} | {r['deletion_auc_ordered']:.2f}/"
                  f"{r['deletion_auc_random']:.2f} | {r['stability_spearman']:.2f} |")
    (RESULTS / "xai_eval.md").write_text("\n".join(md))


if __name__ == "__main__":
    evaluate()
