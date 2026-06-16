"""
verify_sigproc.py - acceptance check for the advanced signal-processing modules
(kurtogram / cepstrum / spectral kurtosis) added ahead of Stage-2 ML.

Run from the repo root:
    python -m tests.verify_sigproc

PASS criteria (synthetic BPFO-style signal: impacts at a known rate exciting a
known resonance, plus a stronger shaft tone and noise):
  1. KURTOGRAM   : the optimal demodulation band overlaps the true resonance
                   (and is NOT the shaft-tone band).
  2. CEPSTRUM    : a confirmed rahmonic series at the true impact rate
                   (within physics.match_tolerance_pct).
  3. SPECTRAL SK : the top impulsive band contains the true resonance.
  4. DIAGNOSE    : physics.diagnose populates the new kurtogram / cepstrum /
                   spectral_kurtosis fields on a real recording (skipped with a
                   note if no recording is present under data/zht1_raw/).

ASCII-only output.
"""
from __future__ import annotations

import math
import sys

import numpy as np

from config import load_config
from physics.cepstrum import detect_rahmonics, real_cepstrum
from physics.kurtogram import fast_kurtogram
from physics.spectral_kurtosis import impulsive_bands, spectral_kurtosis
from tests.verify_phase0 import find_healthy_recording

F_IMPACT = 87.3      # Hz - true impact repetition rate (BPFO-like)
F_RES = 3300.0       # Hz - true excited resonance
TAU = 0.0008         # s  - ring-down time constant
DUR = 4.0            # s


def _synthetic(fs: float) -> np.ndarray:
    rng = np.random.default_rng(42)
    n = int(fs * DUR)
    period = fs / F_IMPACT
    imp = np.zeros(n)
    pos = period
    while pos < n - 1:        # fractional-delay placement (no period quantization)
        i = int(pos)
        frac = pos - i
        imp[i] += 1.0 - frac
        imp[i + 1] += frac
        pos += period
    t_k = np.arange(int(0.005 * fs)) / fs
    kernel = np.exp(-t_k / TAU) * np.sin(2 * math.pi * F_RES * t_k)
    t = np.arange(n) / fs
    return (np.convolve(imp, kernel)[:n]
            + 2.0 * np.sin(2 * math.pi * 33.4 * t)
            + 0.1 * rng.standard_normal(n))


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  signal-processing verification (kurtogram/cepstrum/SK)")
    print("=" * 70)

    cfg = load_config()
    fs = float(cfg["resample"]["model_fs"])
    tol_pct = float(cfg["physics"]["match_tolerance_pct"])
    sig = _synthetic(fs)
    print(f"\nsynthetic signal: impacts at {F_IMPACT} Hz exciting a {F_RES} Hz "
          f"resonance,\n+ 33.4 Hz shaft tone (stronger) + noise; "
          f"{len(sig):,} samples @ {fs:.0f} Hz")

    # --- 1. kurtogram ---
    opt = fast_kurtogram(sig, fs, cfg=cfg)["optimal"]
    c1 = (opt["low_hz"] < F_RES + 500.0) and (opt["high_hz"] > F_RES - 500.0) \
        and (opt["low_hz"] > 100.0)
    print(f"\n[kurtogram] optimal band {opt['low_hz']:.0f}-{opt['high_hz']:.0f} Hz "
          f"(level {opt['level']:.2f}, kurtosis {opt['kurtosis']:.2f})")
    print(f"  [{'PASS' if c1 else 'FAIL'}] band overlaps the {F_RES:.0f} Hz "
          f"resonance and avoids the shaft tone")

    # --- 2. cepstrum ---
    q, cep = real_cepstrum(sig, fs, cfg=cfg)
    series = detect_rahmonics(q, cep, cfg=cfg)
    confirmed = [s for s in series if s["confirmed"]]
    hits = [s for s in confirmed
            if abs(s["frequency_hz"] - F_IMPACT) <= F_IMPACT * tol_pct / 100.0]
    c2 = bool(hits)
    print(f"\n[cepstrum] {len(series)} series, {len(confirmed)} confirmed; top:")
    for s in series[:3]:
        tag = "CONFIRMED" if s["confirmed"] else "single"
        print(f"  [{tag:9s}] {s['frequency_hz']:8.2f} Hz "
              f"(quefrency {1000.0 * s['quefrency_s']:.2f} ms, "
              f"rahmonics {s['rahmonic_orders']})")
    print(f"  [{'PASS' if c2 else 'FAIL'}] confirmed series at {F_IMPACT} Hz "
          f"(within {tol_pct}%)")

    # --- 3. spectral kurtosis ---
    f, sk = spectral_kurtosis(sig, fs, cfg=cfg)
    bands = impulsive_bands(f, sk, cfg=cfg)
    c3 = bool(bands) and bands[0]["low_hz"] <= F_RES <= bands[0]["high_hz"]
    print(f"\n[spectral kurtosis] {len(bands)} impulsive band(s); top:")
    for b in bands[:3]:
        print(f"  {b['low_hz']:8.0f} - {b['high_hz']:8.0f} Hz  "
              f"max_sk={b['max_sk']:.2f}")
    print(f"  [{'PASS' if c3 else 'FAIL'}] top impulsive band contains "
          f"{F_RES:.0f} Hz")

    # --- 4. diagnose integration ---
    c4 = None
    rec_path = find_healthy_recording()
    if rec_path is None:
        print("\n[diagnose] SKIP - no OROS recording under data/zht1_raw/ "
              "(modules verified on synthetic only)")
    else:
        from physics.diagnose import diagnose
        d = diagnose(rec_path, manual_rpm=float(cfg["shaft"]["rpm"]))
        c4 = (d.kurtogram is not None and "optimal" in d.kurtogram
              and d.cepstrum is not None and "series" in d.cepstrum
              and d.spectral_kurtosis is not None
              and "bands" in d.spectral_kurtosis)
        print(f"\n[diagnose] on {rec_path}:")
        if c4:
            o = d.kurtogram["optimal"]
            print(f"  kurtogram optimal {o['low_hz']:.0f}-{o['high_hz']:.0f} Hz "
                  f"(kurtosis {o['kurtosis']:.2f}); "
                  f"{len(d.cepstrum['series'])} cepstrum series; "
                  f"{len(d.spectral_kurtosis['bands'])} SK band(s)")
        print(f"  [{'PASS' if c4 else 'FAIL'}] Diagnosis carries kurtogram / "
              f"cepstrum / spectral_kurtosis results")

    passed = c1 and c2 and c3 and (c4 is None or c4)
    print("\n" + "=" * 70)
    print("SIGPROC RESULT:", "PASS" if passed else "FAIL",
          "(diagnose integration SKIPPED - no recording)" if c4 is None else "")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
