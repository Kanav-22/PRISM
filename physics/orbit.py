"""
orbit.py - Shaft orbit & centerline analysis from eddy-current proximity probes.

Consumes dis1 (x-axis) and dis2 (y-axis) displacement signals (meters) from
the ZHT1 OROS channels IN3/IN4 (see PROJECT_GUIDE.md sections 4.3 and 5 and
config routing.physics). Detects imbalance (dominant 1X, near-circular orbit)
and misalignment (strong 2X content, elliptical orbit).

Public API (consumed by diagnose.py):
    compute_orbit(dis1, dis2, *, center=True) -> dict
    analyze_orbit(dis1, dis2, fs, fr_hz, *, cfg=None) -> dict

Heuristics are provisional Phase-1 thresholds to be tuned with real fault data
(no real fault recordings exist at the time of writing). All thresholds are
read from config["physics"]["orbit"] -- no magic numbers.

ASCII-only console output (Windows cp1252 safe -- no unicode arrows, degree
sign, or multiply symbol).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import windows as sig_windows

from config import load_config

# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _amp_at(signal: np.ndarray, fs: float, hz: float) -> float:
    """Single-sided amplitude of `signal` at the frequency bin nearest to `hz`.

    Uses a Hann window with amplitude correction (divide by the sum of the
    window coefficients, not N) so that the recovered amplitude of a pure
    sinusoid matches its true peak amplitude within FFT resolution.

    Parameters
    ----------
    signal : 1-D float array
    fs     : sampling frequency (Hz)
    hz     : target frequency (Hz)

    Returns
    -------
    float : corrected single-sided amplitude at the nearest FFT bin to `hz`
    """
    n = len(signal)
    # Periodic Hann (sym=False) to match physics/spectrum.py's convention.
    win = sig_windows.hann(n, sym=False)
    # Amplitude correction: divide by window sum (not n) to recover peak amp.
    win_sum = win.sum()
    spectrum = np.fft.rfft(signal * win)
    # Single-sided amplitude: x2 on all bins EXCEPT DC (index 0) and Nyquist (last).
    amp = np.abs(spectrum) / win_sum
    amp[1:-1] *= 2.0
    # Frequency axis
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    # Nearest bin
    idx = int(np.argmin(np.abs(freqs - hz)))
    return float(amp[idx])


# expose for tests
amp_at = _amp_at


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_orbit(
    dis1: np.ndarray,
    dis2: np.ndarray,
    *,
    center: bool = True,
) -> dict:
    """Build orbit coordinates and basic shape metrics from two probe signals.

    Parameters
    ----------
    dis1 : 1-D float array -- x-axis displacement (meters, eddy-probe IN3)
    dis2 : 1-D float array -- y-axis displacement (meters, eddy-probe IN4)
    center : bool -- if True, subtract each signal's mean (removes centerline
             offset, leaving only the dynamic orbit)

    Returns
    -------
    dict with keys:
      "x"          : np.ndarray -- (centered) x-axis samples
      "y"          : np.ndarray -- (centered) y-axis samples
      "centerline" : (cx, cy)   -- original signal means (meters); always the pre-center means
      "pp_x"       : float      -- peak-to-peak on x axis (meters)
      "pp_y"       : float      -- peak-to-peak on y axis (meters)
      "pp_ratio"   : float      -- min(pp_x, pp_y) / max(pp_x, pp_y) in [0, 1]
                                   1.0 = circular, -> 0.0 = flat line
    """
    x = np.asarray(dis1, dtype=float)
    y = np.asarray(dis2, dtype=float)

    cx = float(x.mean())
    cy = float(y.mean())

    if center:
        x = x - cx
        y = y - cy

    pp_x = float(x.max() - x.min())
    pp_y = float(y.max() - y.min())

    pp_max = max(pp_x, pp_y)
    pp_min = min(pp_x, pp_y)
    if pp_max == 0.0:
        pp_ratio = 0.0
    else:
        pp_ratio = pp_min / pp_max

    return {
        "x": x,
        "y": y,
        "centerline": (cx, cy),
        "pp_x": pp_x,
        "pp_y": pp_y,
        "pp_ratio": pp_ratio,
    }


def analyze_orbit(
    dis1: np.ndarray,
    dis2: np.ndarray,
    fs: float,
    fr_hz: float,
    *,
    cfg: dict | None = None,
) -> dict:
    """Orbit-based imbalance and misalignment diagnostic.

    Computes windowed FFT amplitudes at 1X (fr_hz) and 2X (2*fr_hz) for each
    probe axis, then applies config-driven heuristics to flag findings.

    Parameters
    ----------
    dis1  : x-axis displacement signal (meters)
    dis2  : y-axis displacement signal (meters)
    fs    : sampling frequency (Hz) -- from OROS DAQ, passed by caller
    fr_hz : shaft rotational frequency (Hz) -- provided by caller (manual or 1X estimate)
    cfg   : pre-loaded config dict; if None, loaded from config.yaml

    Returns
    -------
    dict with keys:
      "x_1x", "y_1x"         : float -- 1X amplitude on x/y axis (meters)
      "x_2x", "y_2x"         : float -- 2X amplitude on x/y axis (meters)
      "a1"                   : float -- max(x_1x, y_1x), dominant 1X amplitude
      "a2"                   : float -- max(x_2x, y_2x), dominant 2X amplitude
      "ratio_2x_1x"          : float -- a2 / a1 (0 if a1 == 0)
      "one_x_dominance"      : float -- a1 / (a1 + a2) (0 if both zero)
      "pp_ratio"             : float -- orbit circularity (from compute_orbit)
      "centerline"           : (cx, cy) -- mean offsets removed (meters)
      "findings"             : list[dict] -- each {"name", "severity", "note"}

    Heuristics (provisional Phase-1 -- to be tuned with real fault data):
      imbalance:    one_x_dominance >= imbalance_1x_dominance
                    AND pp_ratio > ellipticity_flat (near-circular orbit)
                    -> severity "elevated"
      misalignment: ratio_2x_1x >= misalignment_2x_1x_ratio
                    OR pp_ratio < ellipticity_flat (strongly elliptical)
                    -> severity "elevated"
      If neither threshold is crossed -> severity "none"

    All threshold values are read from cfg["physics"]["orbit"]:
      misalignment_2x_1x_ratio  (default 0.5)
      imbalance_1x_dominance    (default 0.7)
      ellipticity_flat          (default 0.4)
    """
    if cfg is None:
        cfg = load_config()

    orbit_cfg = cfg["physics"]["orbit"]
    thr_mis   = float(orbit_cfg["misalignment_2x_1x_ratio"])
    thr_imb   = float(orbit_cfg["imbalance_1x_dominance"])
    thr_flat  = float(orbit_cfg["ellipticity_flat"])

    # Orbit shape metrics
    orbit = compute_orbit(dis1, dis2, center=True)
    pp_ratio   = orbit["pp_ratio"]
    centerline = orbit["centerline"]

    # Spectral amplitudes at 1X and 2X on each axis
    x_sig = orbit["x"]
    y_sig = orbit["y"]

    x_1x = _amp_at(x_sig, fs, fr_hz)
    y_1x = _amp_at(y_sig, fs, fr_hz)
    x_2x = _amp_at(x_sig, fs, 2.0 * fr_hz)
    y_2x = _amp_at(y_sig, fs, 2.0 * fr_hz)

    a1 = max(x_1x, y_1x)
    a2 = max(x_2x, y_2x)

    ratio_2x_1x    = (a2 / a1) if a1 != 0.0 else 0.0
    one_x_dominance = (a1 / (a1 + a2)) if (a1 + a2) != 0.0 else 0.0

    # --- Heuristic findings ---
    findings: list[dict] = []

    # Imbalance: 1X dominant AND orbit roughly circular
    imb_spectral = one_x_dominance >= thr_imb
    imb_circular = pp_ratio > thr_flat
    if imb_spectral and imb_circular:
        sev = "elevated"
        note = (
            f"1X dominance={one_x_dominance:.2f} (>= threshold {thr_imb}); "
            f"orbit pp_ratio={pp_ratio:.2f} (> ellipticity_flat {thr_flat}); "
            "near-circular orbit with strong 1X -> imbalance likely"
        )
    else:
        sev = "none"
        note = (
            f"1X dominance={one_x_dominance:.2f}; "
            f"pp_ratio={pp_ratio:.2f}; "
            "imbalance criteria not met"
        )
    findings.append({"name": "imbalance", "severity": sev, "note": note})

    # Misalignment: strong 2X content OR strongly elliptical orbit
    mis_spectral  = ratio_2x_1x >= thr_mis
    mis_elliptic  = pp_ratio < thr_flat
    if mis_spectral or mis_elliptic:
        sev = "elevated"
        reasons: list[str] = []
        if mis_spectral:
            reasons.append(
                f"2X/1X ratio={ratio_2x_1x:.2f} (>= threshold {thr_mis})"
            )
        if mis_elliptic:
            reasons.append(
                f"orbit pp_ratio={pp_ratio:.2f} (< ellipticity_flat {thr_flat}), strongly elliptical"
            )
        note = "; ".join(reasons) + " -> misalignment likely"
    else:
        sev = "none"
        note = (
            f"2X/1X ratio={ratio_2x_1x:.2f}; "
            f"pp_ratio={pp_ratio:.2f}; "
            "misalignment criteria not met"
        )
    findings.append({"name": "misalignment", "severity": sev, "note": note})

    return {
        "x_1x": x_1x,
        "y_1x": y_1x,
        "x_2x": x_2x,
        "y_2x": y_2x,
        "a1": a1,
        "a2": a2,
        "ratio_2x_1x": ratio_2x_1x,
        "one_x_dominance": one_x_dominance,
        "pp_ratio": pp_ratio,
        "centerline": centerline,
        "findings": findings,
    }


# ---------------------------------------------------------------------------
# Demo / smoke-test entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import math

    FS = 25600.0   # Hz - sample OROS recordings
    FR = 33.4      # Hz - shaft frequency
    N  = int(FS)   # 1 second of data

    t = np.arange(N) / FS

    # (a) Near-circular pure-1X orbit -- imbalance-like
    # x and y are 90 deg out of phase at 1X; equal amplitudes -> circular
    amp_1x = 50e-6  # 50 micrometres
    dis1_a = amp_1x * np.cos(2 * math.pi * FR * t)
    dis2_a = amp_1x * np.sin(2 * math.pi * FR * t)

    # (b) Elliptical orbit with strong 2X -- misalignment-like
    # x is dominated by 1X, y by 2X; different amplitudes -> elliptical + strong 2X
    dis1_b = 30e-6 * np.cos(2 * math.pi * FR * t)
    dis2_b = 60e-6 * np.cos(2 * math.pi * 2 * FR * t)

    print("=" * 60)
    print("orbit.py -- smoke test  (ASCII only, cp1252 safe)")
    print("=" * 60)

    for label, d1, d2 in (
        ("(a) near-circular 1X [imbalance-like]",    dis1_a, dis2_a),
        ("(b) elliptical + strong 2X [misaligment]", dis1_b, dis2_b),
    ):
        print(f"\nCase {label}")
        result = analyze_orbit(d1, d2, FS, FR)
        print(f"  1X amp  : x={result['x_1x']*1e6:.2f} um  y={result['y_1x']*1e6:.2f} um")
        print(f"  2X amp  : x={result['x_2x']*1e6:.2f} um  y={result['y_2x']*1e6:.2f} um")
        print(f"  a1={result['a1']*1e6:.2f} um  a2={result['a2']*1e6:.2f} um")
        print(f"  2X/1X ratio    : {result['ratio_2x_1x']:.3f}")
        print(f"  1X dominance   : {result['one_x_dominance']:.3f}")
        print(f"  orbit pp_ratio : {result['pp_ratio']:.3f}")
        cx, cy = result["centerline"]
        print(f"  centerline     : ({cx*1e6:.2f} um, {cy*1e6:.2f} um)")
        print("  findings:")
        for f in result["findings"]:
            print(f"    [{f['severity'].upper():8s}] {f['name']:14s} | {f['note']}")

    print("\n[orbit] done.")
