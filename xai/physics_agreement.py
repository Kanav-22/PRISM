"""
physics_agreement.py - THE headline XAI check: does the model agree with physics?

The model is a black box; physics is ground truth. This compares the model's
OUTPUT (its predicted bearing class on a recording) against INDEPENDENT physics
evidence computed on the same signal: the Hilbert envelope spectrum matched
against the theoretical fault-frequency harmonic combs derived from bearing
GEOMETRY (physics/fault_frequencies - the single source). Because those combs come
from geometry, not the model, agreement is a real closed-loop validation, not
circular.

It also reports WHERE the model looks (occlusion attribution - typically the
impact-excited resonance band), and it is HONEST: when the model's class is not the
family physics sees, it SURFACES the disagreement (physics wins).

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
import torch

from config import load_config
from ingestion.windowing import make_windows
from physics.fault_frequencies import BearingGeometry, fault_lines
from physics.spectrum import detect_peaks, envelope_spectrum
from xai.attribution import frequency_importance, top_frequencies

# fault family -> health class and back
FAMILY_CLASS = {"BPFO": "outer_race", "BPFI": "inner_race",
                "BSF": "ball_fault", "BDF": "ball_fault"}
CLASS_FAMILIES = {"outer_race": ["BPFO"], "inner_race": ["BPFI"],
                  "ball_fault": ["BSF", "BDF"]}


@torch.no_grad()
def _model_predict(model, signal, *, window_size, cfg, device):
    """Majority/mean-prob class over windows of the recording."""
    windows = make_windows(signal, window_size=window_size, stride=window_size,
                           normalize=cfg["windowing"]["normalize"], verbose=False)
    t = torch.from_numpy(windows).unsqueeze(1).to(device)
    probs = torch.softmax(model(t)["class_logits"], dim=1).mean(0).cpu().numpy()
    return probs


def physics_family_energy(signal, fs, geom, fr_hz, *, cfg):
    """Per-family physics evidence from the envelope spectrum, computed with the
    SAME chain as physics.diagnose (single source of truth): kurtogram-selected
    demodulation band, shaft-comb precedence in matching, harmonic-series +
    modulation-depth confirmation. Keeping this aligned with the engine is what
    makes the agreement check honest - a stale parallel method here would
    contradict the authoritative diagnosis.

    Returns (energy_by_class, matched_lines_by_family, families) where families
    is the diagnose-style confirmation dict.
    """
    from physics import kurtogram, spectrum
    from physics.diagnose import envelope_evidence

    pcfg = cfg["physics"]
    adv = pcfg.get("advanced", {})
    kg_band = None
    if adv.get("enabled", False) and adv.get("use_kurtogram_band", False):
        opt = kurtogram.fast_kurtogram(signal, fs, cfg=cfg)["optimal"]
        kg_band = [max(opt["low_hz"], 1.0), opt["high_hz"]]
    bearing_lines = [l for l in fault_lines(fr_hz, geom, cfg=cfg)
                     if l.family != "shaft"]
    comb_fr = None
    if bool(pcfg.get("shaft_comb_precedence", False)):
        est = spectrum.estimate_shaft_hz(signal, fs, expected_hz=fr_hz, cfg=cfg)
        comb_fr = est if (est is not None and est > 0) else fr_hz
    ev = envelope_evidence(signal, fs, bearing_lines, cfg=cfg,
                           comb_fr_hz=comb_fr, kurtogram_band=kg_band)
    matches = ev["matches"]
    families = ev["families"]

    energy_fam, matched = {}, {}
    for fam in ("BPFO", "BPFI", "BSF", "BDF"):
        mk = [{"label": m["label"], "theoretical_hz": m["theoretical_hz"],
               "peak_hz": m["peak_hz"], "amp": m["amp"]}
              for m in matches if m["family"] == fam and m["kind"] == "harmonic"]
        energy_fam[fam] = float(sum(m["amp"] for m in mk))
        matched[fam] = mk
    energy_class = {
        "outer_race": energy_fam["BPFO"],
        "inner_race": energy_fam["BPFI"],
        "ball_fault": energy_fam["BSF"] + energy_fam["BDF"],
    }
    return energy_class, matched, families


def check_agreement(model, signal, fs, *, window_size, geom, fr_hz,
                    cfg=None, device=None, class_names=None):
    """Full physics-agreement report for one recording. Returns a dict."""
    cfg = cfg or load_config()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    class_names = class_names or cfg["classes"]["names"]
    xcfg = cfg["xai"]

    probs = _model_predict(model, signal, window_size=window_size, cfg=cfg, device=device)
    ci = int(probs.argmax())
    predicted = class_names[ci]

    energy_class, matched, families = physics_family_energy(
        signal, fs, geom, fr_hz, cfg=cfg)
    # which fault family does physics see? Same rule as physics.diagnose:
    # CONFIRMED families only (harmonic series + modulation depth), dominant
    # by amplitude. No confirmation -> normal.
    confirmed = {f: d for f, d in families.items() if d.get("confirmed")}
    if confirmed:
        top_fam = max(confirmed.items(), key=lambda kv: kv[1]["max_amp"])[0]
        physics_family = FAMILY_CLASS.get(top_fam, "normal")
    else:
        physics_family = "normal"

    # where does the model look? (occlusion attribution on a representative window)
    win = signal[len(signal) // 2: len(signal) // 2 + window_size]
    centers, imp, _, _ = frequency_importance(
        model, win, fs=fs, class_idx=ci, n_bands=int(xcfg["occlusion_bands"]),
        fmax=float(xcfg["occlusion_fmax_hz"]), device=device)
    model_top = top_frequencies(centers, imp, k=4)

    agree = (predicted == physics_family)

    # overlay for the model's predicted family: theoretical lines + matched peaks
    overlay = []
    if predicted in CLASS_FAMILIES:
        for fam in CLASS_FAMILIES[predicted]:
            overlay.extend(matched.get(fam, []))

    return {
        "predicted": predicted,
        "confidence": float(probs[ci]),
        "probs": {class_names[i]: float(probs[i]) for i in range(len(class_names))},
        "physics_family": physics_family,
        "physics_energy": energy_class,
        "agree": bool(agree),
        "model_top_freqs": model_top,
        "overlay": overlay,
        "fr_hz": fr_hz,
    }


def print_agreement(rep: dict) -> None:
    print("=" * 70)
    print("PRISM_BEST  ::  physics-agreement check")
    print("=" * 70)
    print(f"model predicts : {rep['predicted'].upper()}  (confidence {rep['confidence']:.2f})")
    print(f"physics sees   : {rep['physics_family'].upper()}  "
          f"(envelope-comb energy by class: "
          + ", ".join(f"{k}={v:.3f}" for k, v in rep['physics_energy'].items()) + ")")
    print(f"shaft fr       : {rep['fr_hz']:.2f} Hz")
    print(f"model attends  : " + ", ".join(f"{f:.0f}Hz" for f, _ in rep['model_top_freqs'])
          + "  (occlusion-important bands; the impact-excited resonance)")
    if rep["overlay"]:
        print("model-class fault lines confirmed in the envelope spectrum:")
        for m in rep["overlay"][:6]:
            print(f"  {m['label']:10s} theory={m['theoretical_hz']:8.2f} "
                  f"peak={m['peak_hz']:8.2f} Hz  amp={m['amp']:.4f}")
    verdict = "MODEL AGREES WITH PHYSICS" if rep["agree"] else \
              "DISAGREEMENT - physics wins (surfaced, not hidden)"
    print(f"\nVERDICT: {verdict}")
    print("=" * 70)


if __name__ == "__main__":
    import sys
    from ingestion.cwru_loader import load_cwru_file
    from ingestion.resample import resample_signal
    from xai.attribution import load_model
    if len(sys.argv) < 2:
        print("usage: python -m xai.physics_agreement <cwru_file.mat> [ckpt]")
        raise SystemExit(1)
    cfg = load_config()
    ckpt = sys.argv[2] if len(sys.argv) > 2 else cfg["model"]["transfer"]["pretrained"]
    model, ck, dev = load_model(ckpt, cfg=cfg)
    cr = load_cwru_file(sys.argv[1], verbose=False)
    fs = float(cfg["resample"]["model_fs"])
    sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)
    b = cfg["cwru"]["bearing"]
    geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
    fr = (cr.rpm or cfg["cwru"]["rpm_default"]) / 60.0
    rep = check_agreement(model, sig, fs, window_size=ck["window_size"], geom=geom,
                          fr_hz=fr, cfg=cfg, device=dev)
    print_agreement(rep)
