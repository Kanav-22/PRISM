"""
verify_phase4.py - Phase 4 acceptance check (XAI).

Run from the repo root:
    python -m tests.verify_phase4

Checks, using the CWRU-pretrained model on real CWRU fault recordings:
  1. physics_agreement: on a clear inner-race and a clear outer-race recording, the
     model's predicted class matches the family physics independently sees in the
     envelope spectrum (BPFI / BPFO harmonic comb) -> MODEL AGREES WITH PHYSICS.
  2. attribution: occlusion gives a non-empty model-important frequency set.
  3. SHAP: frequency-band SHAP runs and returns ranked supporting frequencies.
  4. counterfactual: a minimal change flips a fault window toward 'healthy'.

Honesty note: the check is allowed to SURFACE disagreement (physics wins). The two
recordings used here are clear 0.007 in seeded faults where agreement is unambiguous.

Requires model/saved/pretrain_best.pt (run model.pretrain_cwru) and data/cwru/*.mat.
ASCII-only output.
"""
from __future__ import annotations

import sys
from pathlib import Path

from config import load_config, resolve_path
from ingestion.cwru_loader import load_cwru_file
from ingestion.resample import resample_signal
from physics.fault_frequencies import BearingGeometry
from xai.attribution import frequency_importance, load_model, top_frequencies
from xai.counterfactual import counterfactual
from xai.physics_agreement import check_agreement
from xai.shap_analysis import explain_shap


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 4 verification (XAI)")
    print("=" * 70)
    cfg = load_config()
    ckpt = resolve_path(cfg["model"]["transfer"]["pretrained"], cfg=cfg)
    cwru = resolve_path("paths.cwru_dir", cfg=cfg)
    if not ckpt.exists():
        print(f"[SKIP] no pretrained model at {ckpt}; run `python -m model.pretrain_cwru`")
        return 1
    if not (cwru / "IR007_0.mat").exists():
        print(f"[SKIP] CWRU data missing in {cwru}; run `python data/download_cwru.py`")
        return 1

    model, ck, dev = load_model(ckpt, cfg=cfg)
    fs = float(cfg["resample"]["model_fs"])
    ws = ck["window_size"]
    b = cfg["cwru"]["bearing"]
    geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
    print(f"[model] {ck['arch']} window={ws} dev={dev} (CWRU-pretrained)")

    def load_sig(name):
        cr = load_cwru_file(cwru / name, verbose=False)
        sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)
        fr = (cr.rpm or cfg["cwru"]["rpm_default"]) / 60.0
        return sig, fr

    # 1. physics agreement on a clear inner and outer race fault
    print("\n[1] physics-agreement (model label vs independent envelope physics):")
    agree_ok = True
    for name, expect in (("IR007_0.mat", "inner_race"), ("OR007@6_0.mat", "outer_race")):
        sig, fr = load_sig(name)
        rep = check_agreement(model, sig, fs, window_size=ws, geom=geom, fr_hz=fr, cfg=cfg)
        ok = rep["agree"] and rep["predicted"] == expect
        agree_ok = agree_ok and ok
        print(f"    {name:14s} model={rep['predicted']:11s} physics={rep['physics_family']:11s} "
              f"conf={rep['confidence']:.2f}  agree={rep['agree']}  [{'OK' if ok else 'FAIL'}]")

    # 2. attribution
    sig, fr = load_sig("IR007_0.mat")
    win = sig[len(sig) // 2: len(sig) // 2 + ws]
    centers, imp, cidx, _ = frequency_importance(model, win, fs=fs, device=dev)
    topf = top_frequencies(centers, imp, k=5)
    c_attr = len(topf) > 0
    print(f"\n[2] attribution top model freqs (IR007): "
          f"{[round(f) for f, _ in topf]} Hz  [{'OK' if c_attr else 'FAIL'}]")

    # 3. SHAP (modest nsamples for speed)
    shp = explain_shap(model, win, fs=fs, n_bands=20, nsamples=80, device=dev, cfg=cfg)
    c_shap = (len(shp["centers"]) == 20 and isinstance(shp["top_frequencies"], list))
    print(f"[3] SHAP top supporting freqs (IR007): "
          f"{[round(f) for f, _ in shp['top_frequencies'][:5]]} Hz  [{'OK' if c_shap else 'FAIL'}]")

    # 4. counterfactual
    cf = counterfactual(model, win, fs=fs, device=dev, cfg=cfg)
    c_cf = (cf["rel_l2_change"] > 0 and
            (cf["success"] or cf["final_target_prob"] >= cf["original_probs"][cf["target_index"]]))
    print(f"[4] counterfactual flip->healthy: success={cf['success']} "
          f"steps={cf['steps_used']} change={cf['rel_l2_change'] * 100:.1f}%  "
          f"top changed {[round(f) for f, _ in cf['top_changed_freqs'][:4]]} Hz  "
          f"[{'OK' if c_cf else 'FAIL'}]")

    print("\n--- PHASE 4 CRITERIA ---")
    print(f"  [{'PASS' if agree_ok else 'FAIL'}] model AGREES WITH PHYSICS on clear inner+outer faults")
    print(f"  [{'PASS' if c_attr else 'FAIL'}] occlusion attribution produces model-important freqs")
    print(f"  [{'PASS' if c_shap else 'FAIL'}] frequency-band SHAP runs")
    print(f"  [{'PASS' if c_cf else 'FAIL'}] counterfactual produces a minimal change toward healthy")

    passed = agree_ok and c_attr and c_shap and c_cf
    print("\n" + "=" * 70)
    print("PHASE 4 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
