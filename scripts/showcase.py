"""
showcase.py - run the WHOLE pipeline on one recording and print every layer.

A single command to inspect physics + model + XAI (attribution / physics-agreement /
counterfactual) + RAG advice (Groq if a key is set, else offline template).

  python -m scripts.showcase                         # default: ZHT1 healthy sample
  python -m scripts.showcase data/cwru/IR007_0.mat   # CWRU fault: full closed loop
  python -m scripts.showcase <recording.txt> [rpm]   # any OROS recording
  add --shap for the (slower) Kernel-SHAP frequency attribution

ASCII-only output.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from config import load_config

LINE = "=" * 74


def _hdr(title):
    print("\n" + LINE)
    print(title)
    print(LINE)


def _showcase_oros(path, rpm, with_shap):
    """ZHT1 / OROS recording: physics is authoritative; model is indicative."""
    from api.service import process_recording
    from xai.attribution import frequency_importance, load_model, top_frequencies

    cfg = load_config()
    _hdr(f"PRISM_BEST showcase  ::  {Path(path).name}  (OROS recording)")
    rep = process_recording(path, with_advice=True, with_model=True, save=False,
                            manual_rpm=rpm)
    d = rep["diagnosis"]
    print("\n[PHYSICS - ground truth]")
    print(f"  verdict={d['verdict']}  severity={d['severity']}  "
          f"health_index={d['health_index']:.0f}/100  shaft={d['shaft']['rpm']:.0f}rpm")
    if d.get("iso"):
        print(f"  ISO 20816 zone {d['iso']['zone']}  ({d['iso']['v_rms_mm_s']:.2f} mm/s, "
              f"{d['iso'].get('method','')})")
    print(f"  summary: {d['summary']}")
    if d.get("matches"):
        print("  matched fault lines:")
        for m in sorted(d["matches"], key=lambda x: -x["amp"])[:5]:
            print(f"    {m['label']:14s} theory={m['theoretical_hz']:7.2f} "
                  f"peak={m['peak_hz']:7.2f} Hz  dev={m['deviation_pct']:+5.2f}%")

    mdl = rep.get("model")
    print("\n[MODEL - INDICATIVE ONLY (CWRU-pretrained, not transferred to ZHT1)]")
    if mdl and mdl.get("result"):
        r = mdl["result"]
        print(f"  raw={r['raw_class_name']} ({r['raw_confidence']:.2f})  "
              f"consensus={r['consensus_name']}  severity={r['severity']['level']}")
        print("  (a fault call on healthy ZHT1 data is the expected pre-transfer domain "
              "gap; physics is authoritative)")
    elif mdl:
        print(f"  {mdl.get('note')}")
    else:
        print("  model pass not available")

    # XAI attribution on the acc channel
    try:
        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
        cfgm = cfg["resample"]["model_fs"]
        ckpt = cfg["model"]["transfer"]["pretrained"]
        model, ck, dev = load_model(ckpt, cfg=cfg)
        oros = load_oros(path, verbose=False)
        sig = resample_signal(oros.channel(cfg["routing"]["model"][0]), oros.fs, cfgm, verbose=False)
        win = sig[len(sig) // 2: len(sig) // 2 + ck["window_size"]]
        centers, imp, _, _ = frequency_importance(model, win, fs=cfgm, device=dev)
        print("\n[XAI - attribution]")
        print(f"  model-important frequencies: {[round(f) for f, _ in top_frequencies(centers, imp, k=5)]} Hz")
    except Exception as e:  # noqa: BLE001
        print(f"\n[XAI] skipped: {e}")

    _print_advice(rep["advice"])


def _showcase_cwru(path, with_shap):
    """CWRU recording: the full closed loop (model + physics-agreement + XAI + advice)."""
    import torch

    from ingestion.cwru_loader import load_cwru_file
    from ingestion.resample import resample_signal
    from physics.fault_frequencies import BearingGeometry
    from rag.advisor import advise
    from xai.attribution import (frequency_importance, load_model, normalize_window,
                                 predict_probs, top_frequencies)
    from xai.counterfactual import counterfactual
    from xai.physics_agreement import check_agreement

    cfg = load_config()
    _hdr(f"PRISM_BEST showcase  ::  {Path(path).name}  (CWRU recording)")
    model, ck, dev = load_model(cfg["model"]["transfer"]["pretrained"], cfg=cfg)
    cr = load_cwru_file(path, verbose=False)
    fs = float(cfg["resample"]["model_fs"])
    sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)
    b = cfg["cwru"]["bearing"]
    geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
    fr = (cr.rpm or cfg["cwru"]["rpm_default"]) / 60.0

    rep = check_agreement(model, sig, fs, window_size=ck["window_size"], geom=geom,
                          fr_hz=fr, cfg=cfg, device=dev)
    print("\n[PHYSICS-AGREEMENT - the headline check]")
    print(f"  model predicts: {rep['predicted'].upper()} ({rep['confidence']:.2f})")
    print(f"  physics sees  : {rep['physics_family'].upper()}  "
          + ", ".join(f"{k}={v:.3f}" for k, v in rep['physics_energy'].items()))
    print(f"  VERDICT: {'MODEL AGREES WITH PHYSICS' if rep['agree'] else 'DISAGREEMENT (physics wins)'}")
    if rep["overlay"]:
        for m in rep["overlay"][:4]:
            print(f"    {m['label']:10s} theory={m['theoretical_hz']:7.2f} "
                  f"peak={m['peak_hz']:7.2f} Hz")

    win = sig[len(sig) // 2: len(sig) // 2 + ck["window_size"]]
    centers, imp, _, _ = frequency_importance(model, win, fs=fs, device=dev)
    print("\n[XAI - attribution]")
    print(f"  model-important freqs: {[round(f) for f, _ in top_frequencies(centers, imp, k=5)]} Hz "
          f"(impact-excited resonance band)")
    if with_shap:
        from xai.shap_analysis import explain_shap
        shp = explain_shap(model, win, fs=fs, n_bands=20, nsamples=80, device=dev, cfg=cfg)
        print(f"  SHAP top freqs       : {[round(f) for f, _ in shp['top_frequencies'][:5]]} Hz")
    cf = counterfactual(model, win, fs=fs, device=dev, cfg=cfg)
    print("\n[XAI - counterfactual]")
    print(f"  minimal change to read healthy: success={cf['success']} "
          f"change={cf['rel_l2_change']:.1f}%  at {[round(f) for f, _ in cf['top_changed_freqs'][:4]]} Hz")

    diag = {"verdict": rep["predicted"], "shaft_rpm": fr * 60.0,
            "matched": [{"label": m["label"], "hz": m["peak_hz"]} for m in rep["overlay"][:5]]}
    _print_advice(advise(diag, cfg=cfg))


def _print_advice(adv):
    # advise() returns {"advice": ...}; service wraps it as {"text": ...}
    text = adv.get("text") or adv.get("advice") or ""
    _hdr(f"RAG ADVICE  (backend={adv.get('backend')})")
    print("citations:", adv.get("citations"))
    print()
    print(text[:1400])


def main():
    args = [a for a in sys.argv[1:] if a != "--shap"]
    with_shap = "--shap" in sys.argv
    cfg = load_config()
    if args:
        path = args[0]
        rpm = float(args[1]) if len(args) > 1 else None
    else:
        from tests.verify_phase0 import find_healthy_recording
        path = str(find_healthy_recording())
        rpm = float(cfg["shaft"]["rpm"])

    if str(path).lower().endswith(".mat"):
        _showcase_cwru(path, with_shap)
    else:
        _showcase_oros(path, rpm, with_shap)
    print("\n" + LINE)
    print("showcase complete.")
    print(LINE)


if __name__ == "__main__":
    main()
