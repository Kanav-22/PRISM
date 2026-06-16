"""
physics/kurtogram.py -- Fast kurtogram: find the optimal demodulation band.

Public API (consumed by physics/diagnose.py):
  fast_kurtogram(signal, fs, *, max_level=None, cfg=None) -> dict
      {"nbands":       list[int]          band count per tree row,
       "levels":       list[float]        log2(nbands) per row,
       "freq_centers": list[np.ndarray]   band center frequencies (Hz) per row,
       "kurtosis":     list[np.ndarray]   envelope kurtosis per band per row,
       "optimal":      {"center_hz", "bandwidth_hz", "low_hz", "high_hz",
                        "level", "kurtosis"},
       "max_level":    int}

  optimal_band(signal, fs, *, max_level=None, cfg=None) -> dict
      Just the "optimal" entry above.

Method (Antoni 2007, "Fast computation of the kurtogram for the detection of
transient faults"): scan a 1/3-binary tree of frequency bands -- at integer
level k the [0, fs/2] axis splits into 2^k equal bands, at the intermediate
level into 3*2^(k-1) bands -- and compute the kurtosis of each band's complex
envelope. A repetitive impact source (e.g. a BPFO defect striking the outer
race) maximizes envelope kurtosis in the band capturing the excited structural
resonance; that band is the optimal demodulation band for envelope analysis.

Implementation note: bands are isolated EXACTLY in the frequency domain (rfft
bin slicing; the inverse FFT of a slice IS the demodulated, critically
decimated complex envelope of that band), rather than with the original
paper's quasi-analytic FIR filter pyramid. Same band tree, same kurtosis
statistic, exact band edges, no filter leakage.

Kurtosis convention (complex envelope x): kurt = E|x|^4 / (E|x|^2)^2 - 2,
so stationary Gaussian noise -> ~0, a pure tone -> -1, repetitive impacts ->
large positive.

All parameters (max_level, min_band_samples) come from
config["physics"]["kurtogram"]; caller overrides are accepted.
ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math

import numpy as np

from config import load_config


def _resolve_cfg(cfg: dict | None) -> dict:
    """Return the loaded config, using the caller's dict if supplied."""
    return cfg if cfg is not None else load_config()


def _envelope_kurtosis(band: np.ndarray) -> float:
    """Kurtosis of a complex envelope: E|x|^4 / (E|x|^2)^2 - 2."""
    x = band - band.mean()
    p2 = float(np.mean(np.abs(x) ** 2))
    if p2 <= 0.0:
        return 0.0
    return float(np.mean(np.abs(x) ** 4) / (p2 * p2) - 2.0)


def _band_counts(max_level: int) -> list[int]:
    """Band counts of the 1/3-binary tree: 2, 3, 4, 6, 8, 12, ... <= 2^max_level."""
    counts: set[int] = set()
    for k in range(1, max_level + 1):
        counts.add(2 ** k)
        counts.add(3 * 2 ** (k - 1))
    return sorted(c for c in counts if c <= 2 ** max_level)


def fast_kurtogram(
    signal: np.ndarray,
    fs: float,
    *,
    max_level: int | None = None,
    cfg: dict | None = None,
) -> dict:
    """Compute the kurtogram and locate the optimal demodulation band.

    Parameters
    ----------
    signal : array_like, shape (N,)
        Input time-domain signal (e.g. accelerometer, m/s^2).
    fs : float
        Sampling frequency in Hz.
    max_level : int, optional
        Tree depth. Default: config["physics"]["kurtogram"]["max_level"].
        Rows whose bands would hold fewer than min_band_samples complex
        samples are dropped (the statistic becomes unreliable).
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    dict (see module docstring). "optimal" holds the band with the highest
    envelope kurtosis across every row of the tree.
    """
    c = _resolve_cfg(cfg)
    kcfg = c["physics"]["kurtogram"]
    max_level = int(max_level) if max_level is not None else int(kcfg["max_level"])
    min_band = int(kcfg["min_band_samples"])
    trim_frac = float(kcfg["edge_trim_frac"])

    x = np.asarray(signal, dtype=np.float64)
    x = x - x.mean()
    n = len(x)
    X = np.fft.rfft(x)
    nb_total = n // 2          # usable positive-frequency bins (Nyquist bin dropped)
    df = fs / n                # Hz per FFT bin

    nbands_list: list[int] = []
    levels: list[float] = []
    centers_l: list[np.ndarray] = []
    kurt_l: list[np.ndarray] = []

    for nb in _band_counts(max_level):
        m = nb_total // nb     # complex samples per band (trailing bins ignored)
        if m < min_band:
            break
        kvals = np.empty(nb)
        cvals = np.empty(nb)
        # The record's start/end discontinuity leaks a sharp "click" into the
        # first/last samples of every band envelope; in narrow bands that
        # single spike would fake huge kurtosis. Trim it off both ends.
        trim = int(round(m * trim_frac))
        for b in range(nb):
            env = np.fft.ifft(X[b * m:(b + 1) * m])
            if trim > 0 and m > 4 * trim:
                env = env[trim:-trim]
            kvals[b] = _envelope_kurtosis(env)
            cvals[b] = (b + 0.5) * m * df
        nbands_list.append(nb)
        levels.append(float(math.log2(nb)))
        centers_l.append(cvals)
        kurt_l.append(kvals)

    if not nbands_list:
        raise ValueError(
            f"fast_kurtogram: signal too short ({n} samples) for even a 2-band "
            f"split with min_band_samples={min_band}")

    best_k, best_row, best_band = -np.inf, 0, 0
    for i, kvals in enumerate(kurt_l):
        b = int(np.argmax(kvals))
        if kvals[b] > best_k:
            best_k, best_row, best_band = float(kvals[b]), i, b

    nb = nbands_list[best_row]
    m = nb_total // nb
    low = best_band * m * df
    high = (best_band + 1) * m * df
    optimal = {
        "center_hz": 0.5 * (low + high),
        "bandwidth_hz": high - low,
        "low_hz": low,
        "high_hz": high,
        "level": float(math.log2(nb)),
        "kurtosis": best_k,
    }
    return {"nbands": nbands_list, "levels": levels, "freq_centers": centers_l,
            "kurtosis": kurt_l, "optimal": optimal, "max_level": max_level}


def optimal_band(
    signal: np.ndarray,
    fs: float,
    *,
    max_level: int | None = None,
    cfg: dict | None = None,
) -> dict:
    """Convenience: just the optimal-band dict of fast_kurtogram."""
    return fast_kurtogram(signal, fs, max_level=max_level, cfg=cfg)["optimal"]


# ---------------------------------------------------------------------------
# __main__ demonstration block (ASCII-only output)
# ---------------------------------------------------------------------------

def _print_result(res: dict) -> None:
    print(f"  rows: {len(res['nbands'])} (band counts {res['nbands']})")
    for lvl, nb, kvals, cvals in zip(res["levels"], res["nbands"],
                                     res["kurtosis"], res["freq_centers"]):
        b = int(np.argmax(kvals))
        print(f"  level {lvl:5.2f} ({nb:3d} bands): max kurtosis {kvals[b]:7.3f} "
              f"at {cvals[b]:8.1f} Hz")
    o = res["optimal"]
    print(f"\n  OPTIMAL band: {o['low_hz']:.1f} - {o['high_hz']:.1f} Hz "
          f"(center {o['center_hz']:.1f} Hz, bandwidth {o['bandwidth_hz']:.1f} Hz)")
    print(f"  level {o['level']:.2f}, envelope kurtosis {o['kurtosis']:.3f}")


if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("physics.kurtogram -- fast kurtogram")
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
        print(f"  {len(sig):,} samples @ {model_fs:.0f} Hz (resampled from {rec.fs:.0f})")
        _print_result(fast_kurtogram(sig, model_fs, cfg=c))
    else:
        # Synthetic BPFO-style demo: repetitive impacts exciting a resonance,
        # plus a strong shaft tone and noise. The kurtogram must point at the
        # resonance band, NOT the (higher-energy) shaft tone.
        rng = np.random.default_rng(42)
        FS = 51200.0
        DUR = 4.0
        F_IMPACT = 87.3        # Hz - impact repetition rate (BPFO-like)
        F_RES = 3300.0         # Hz - excited structural resonance
        TAU = 0.0008           # s  - ring-down time constant

        n = int(FS * DUR)
        period = FS / F_IMPACT
        imp = np.zeros(n)
        pos = period
        while pos < n - 1:    # fractional-delay placement (no period quantization)
            i = int(pos)
            frac = pos - i
            imp[i] += 1.0 - frac
            imp[i + 1] += frac
            pos += period
        t_k = np.arange(int(0.005 * FS)) / FS
        kernel = np.exp(-t_k / TAU) * np.sin(2 * math.pi * F_RES * t_k)
        t = np.arange(n) / FS
        sig = (np.convolve(imp, kernel)[:n]
               + 2.0 * np.sin(2 * math.pi * 33.4 * t)
               + 0.1 * rng.standard_normal(n))

        print(f"\nsynthetic: impacts at {F_IMPACT} Hz exciting {F_RES} Hz resonance"
              f" + 33.4 Hz shaft tone + noise")
        _print_result(fast_kurtogram(sig, FS))
        print(f"\n  (expected: optimal band containing {F_RES} Hz)")

    print("\n" + "=" * 60)
    print("Done.")
    print("=" * 60)
