"""
physics/cepstrum.py -- Real / power cepstrum and rahmonic detection.

Public API (consumed by physics/diagnose.py):
  real_cepstrum(signal, fs, *, max_quefrency_s=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (quefrency_s, cepstrum)

  power_cepstrum(signal, fs, *, max_quefrency_s=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (quefrency_s, cepstrum)
      Identical pipeline on log|X|^2; since log|X|^2 = 2 log|X| this equals
      exactly 2 x the real cepstrum (both are provided because both names are
      standard in the bearing literature).

  detect_rahmonics(quefrency_s, cep, *, cfg=None) -> list[dict]
      [{"quefrency_s", "frequency_hz", "amp", "rahmonic_orders", "confirmed"},
       ...]  sorted confirmed-first, then by amplitude descending.

Why a cepstrum: the log-magnitude spectrum of a repetitive impact source is a
comb of harmonics with constant spacing. The cepstrum (inverse FFT of the log
spectrum) collapses that comb into one sharp peak at the impact PERIOD (the
"quefrency", in seconds) plus "rahmonics" at its integer multiples. It thereby
separates the periodic excitation (comb spacing -> quefrency peak) from the
structural transfer path (smooth spectral envelope -> very low quefrency),
which the baseband FFT cannot do. A confirmed rahmonic series at quefrency q0
means a periodic excitation at 1/q0 Hz -- directly comparable to the
theoretical BPFO/BPFI/shaft frequencies from physics/fault_frequencies.

Series confirmation mirrors the diagnose harmonic-series rule: a series is
confirmed only when the fundamental quefrency AND at least one rahmonic are
both detected as peaks (within physics.match_tolerance_pct), rejecting
coincidental single-peak hits.

All parameters (quefrency search window, rahmonic order count) come from
config["physics"]["cepstrum"]; caller overrides are accepted.
ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math

import numpy as np

from config import load_config
from physics.spectrum import detect_peaks

# Relative floor applied to spectral magnitude before log() to avoid log(0).
# A pure numerical guard (like spectrum.py's 0.99 * Nyquist clamp), not a
# physics threshold. The same relative floor is used for real and power so
# power_cepstrum == 2 * real_cepstrum holds exactly.
_REL_FLOOR = 1e-10


def _resolve_cfg(cfg: dict | None) -> dict:
    """Return the loaded config, using the caller's dict if supplied."""
    return cfg if cfg is not None else load_config()


def _cepstrum(signal: np.ndarray, fs: float, power: bool,
              max_quefrency_s: float | None, cfg: dict | None
              ) -> tuple[np.ndarray, np.ndarray]:
    c = _resolve_cfg(cfg)
    if max_quefrency_s is None:
        max_quefrency_s = float(c["physics"]["cepstrum"]["max_quefrency_s"])

    x = np.asarray(signal, dtype=np.float64)
    x = x - x.mean()
    n = len(x)

    mag = np.abs(np.fft.rfft(x))
    floor = float(mag.max()) * _REL_FLOOR
    if floor <= 0.0:
        raise ValueError("cepstrum: signal has zero spectral energy")
    logmag = np.log(np.maximum(mag, floor))
    if power:
        logmag = 2.0 * logmag        # log|X|^2 = 2 log|X|

    cep = np.fft.irfft(logmag, n=n)
    quefrency = np.arange(n) / fs

    cut = min(n, int(max_quefrency_s * fs) + 1)
    return quefrency[:cut], cep[:cut]


def real_cepstrum(
    signal: np.ndarray,
    fs: float,
    *,
    max_quefrency_s: float | None = None,
    cfg: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Real cepstrum: irfft(log|rfft(x)|), truncated to max_quefrency_s.

    Parameters
    ----------
    signal : array_like, shape (N,)
        Input time-domain signal.
    fs : float
        Sampling frequency in Hz.
    max_quefrency_s : float, optional
        Truncate the returned quefrency axis here.
        Default: config["physics"]["cepstrum"]["max_quefrency_s"].
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    quefrency_s : ndarray
        Quefrency axis in seconds (spacing exactly 1/fs).
    cepstrum : ndarray
        Real cepstrum values, same length.
    """
    return _cepstrum(signal, fs, power=False, max_quefrency_s=max_quefrency_s, cfg=cfg)


def power_cepstrum(
    signal: np.ndarray,
    fs: float,
    *,
    max_quefrency_s: float | None = None,
    cfg: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Power cepstrum: irfft(log|rfft(x)|^2) == 2 x real cepstrum.

    Same parameters and return contract as real_cepstrum.
    """
    return _cepstrum(signal, fs, power=True, max_quefrency_s=max_quefrency_s, cfg=cfg)


def detect_rahmonics(
    quefrency_s: np.ndarray,
    cep: np.ndarray,
    *,
    cfg: dict | None = None,
) -> list[dict]:
    """Find quefrency peaks and confirm rahmonic series.

    Peak picking reuses physics.spectrum.detect_peaks (single source of truth
    for peak detection) on |cepstrum| within the configured quefrency window.
    For each candidate fundamental q0 (strongest first), rahmonic orders
    2..n_rahmonics are searched within physics.match_tolerance_pct; a series
    is confirmed when at least one rahmonic matches. Peaks that are themselves
    rahmonics of an already-confirmed series are not reported again.

    Returns
    -------
    list of dict, confirmed series first, then by amplitude descending:
      quefrency_s     : fundamental quefrency (s)
      frequency_hz    : 1 / quefrency_s -- the periodic excitation rate
      amp             : |cepstrum| at the fundamental
      rahmonic_orders : matched rahmonic orders (e.g. [2, 3])
      confirmed       : True when >= 1 rahmonic matched
    """
    c = _resolve_cfg(cfg)
    ccfg = c["physics"]["cepstrum"]
    tol_pct = float(c["physics"]["match_tolerance_pct"])
    n_rah = int(ccfg["n_rahmonics"])
    qmin = float(ccfg["min_quefrency_s"])
    qmax = float(ccfg["max_quefrency_s"])

    q = np.asarray(quefrency_s, dtype=np.float64)
    cv = np.abs(np.asarray(cep, dtype=np.float64))
    mask = (q >= qmin) & (q <= qmax)
    if not np.any(mask):
        return []

    # detect_peaks labels the x-axis "hz"; here the axis is quefrency in s.
    # Dedicated (stricter) prominence bar: the quefrency window holds ~10^4
    # near-Gaussian noise bins, so the spectrum default of 3x median would
    # admit dozens of false peaks and coincidental rahmonic matches.
    min_prom = float(ccfg["peak_min_prominence"]) * float(np.median(cv[mask]))
    peaks = detect_peaks(q[mask], cv[mask], cfg=c, max_peaks=40,
                         min_prominence=min_prom)
    cands = [{"q": p["hz"], "amp": p["amp"]} for p in peaks]  # amp-descending

    series: list[dict] = []
    for cand in cands:
        q0 = cand["q"]
        is_rahmonic_of_reported = any(
            abs(q0 - k * s["quefrency_s"]) <= k * s["quefrency_s"] * tol_pct / 100.0
            for s in series if s["confirmed"]
            for k in range(2, n_rah + 1))
        if is_rahmonic_of_reported:
            continue
        orders: list[int] = []
        for k in range(2, n_rah + 1):
            target = k * q0
            if target > qmax:
                break
            if any(abs(o["q"] - target) <= target * tol_pct / 100.0 for o in cands):
                orders.append(k)
        series.append({
            "quefrency_s": float(q0),
            "frequency_hz": float(1.0 / q0) if q0 > 0 else 0.0,
            "amp": float(cand["amp"]),
            "rahmonic_orders": orders,
            "confirmed": len(orders) >= 1,
        })

    series.sort(key=lambda s: (not s["confirmed"], -s["amp"]))
    return series


# ---------------------------------------------------------------------------
# __main__ demonstration block (ASCII-only output)
# ---------------------------------------------------------------------------

def _print_series(series: list[dict]) -> None:
    if not series:
        print("  (no quefrency peaks detected)")
    for s in series[:6]:
        tag = "CONFIRMED" if s["confirmed"] else "single   "
        print(f"  [{tag}] {s['frequency_hz']:8.2f} Hz  "
              f"(quefrency {1000.0 * s['quefrency_s']:7.3f} ms, "
              f"amp {s['amp']:.4f}, rahmonics {s['rahmonic_orders']})")


if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("physics.cepstrum -- real/power cepstrum + rahmonics")
    print("=" * 60)

    if len(sys.argv) > 1:
        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
        c = load_config()
        rec = load_oros(sys.argv[1], verbose=False)
        acc = rec.channel(c["routing"]["model"][0])
        model_fs = float(c["resample"]["model_fs"])
        sig = resample_signal(acc, rec.fs, model_fs, verbose=False)
        print(f"\nfile: {sys.argv[1]}")
        q, cep = real_cepstrum(sig, model_fs, cfg=c)
        print(f"  quefrency axis: 0 .. {q[-1] * 1000.0:.1f} ms ({len(q)} points)")
        _print_series(detect_rahmonics(q, cep, cfg=c))
    else:
        # Synthetic demo: a harmonic comb spaced 87.3 Hz (as a repetitive
        # impact source produces) -> one cepstral peak at 1/87.3 = 11.45 ms
        # plus rahmonics.
        rng = np.random.default_rng(42)
        FS = 51200.0
        DUR = 4.0
        F0 = 87.3
        n = int(FS * DUR)
        t = np.arange(n) / FS
        sig = sum(np.sin(2 * math.pi * F0 * k * t) for k in range(1, 26))
        sig = sig + 0.2 * rng.standard_normal(n)

        print(f"\nsynthetic: 25-harmonic comb spaced {F0} Hz + noise")
        q, cep = real_cepstrum(sig, FS)
        qp, cp = power_cepstrum(sig, FS)
        print(f"  power == 2 x real cepstrum: {bool(np.allclose(cp, 2.0 * cep))}")
        _print_series(detect_rahmonics(q, cep))
        print(f"\n  (expected: confirmed series at {F0} Hz "
              f"= quefrency {1000.0 / F0:.2f} ms)")

    print("\n" + "=" * 60)
    print("Done.")
    print("=" * 60)
