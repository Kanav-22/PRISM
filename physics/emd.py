"""
physics/emd.py -- Empirical Mode Decomposition (EMD) and Ensemble EMD (EEMD).

Public API (consumed by api/report.py for the Workbench "EMD / EEMD" panel and
available to any DSP analysis):

  emd(signal, *, max_imfs=None, max_sift=None, sd_thresh=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (imfs[shape (k, N)], residue[N])

  eemd(signal, fs, *, ensembles=None, noise_std=None, max_imfs=None,
       seed=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (imfs[shape (k, N)], residue[N])

  imf_features(imfs, fs) -> list[dict]
      [{"index", "energy", "energy_frac", "kurtosis", "freq_hz"}, ...]

Why EMD here: the FFT/envelope/cepstrum chain assumes (piecewise) stationarity.
A bearing fault is the opposite -- short, repetitive impacts that ring the
structural resonance. EMD is fully data-driven and adaptive: it sifts the signal
into a small set of Intrinsic Mode Functions (IMFs), each a narrow-band,
amplitude-and-frequency-modulated oscillation, plus a slow residue (the trend).
The impact-excited resonance collapses into ONE high-frequency, high-kurtosis
IMF -- isolating the fault carrier without us choosing a band by hand (the
kurtogram's job). It is therefore a genuinely independent signal-processing view
that sits alongside the spectrogram / spectral kurtosis / cepstrum.

EMD's weakness is "mode mixing": noise can make one IMF carry oscillations of
very different scale. EEMD (Wu & Huang 2009) fixes this by adding many
realisations of white noise, running EMD on each, and averaging the IMFs index
by index; the added noise populates the whole time-frequency plane so each scale
lands in a consistent IMF, and the zero-mean noise averages out. EEMD is the
shipping default for the panel (mode-mixing makes raw EMD hard to read on real
rig data); plain emd() is kept because EEMD is just an ensemble of it.

Implementation notes:
  - Sifting envelopes are natural cubic splines through the signal maxima /
    minima (Huang 1998). Endpoints are anchored as extrema so the spline does
    not swing freely at the boundaries (a standard, lightweight end-effect
    guard).
  - A sift stops on Huang's normalised SD criterion or max_sift iterations; IMF
    extraction stops when the residue has < 2 maxima or < 2 minima (it is then
    monotonic-enough to be the trend) or max_imfs is reached.
  - All tunables come from config["physics"]["emd"]; caller overrides accepted.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import CubicSpline

from config import load_config


def _resolve_cfg(cfg: dict | None) -> dict:
    return cfg if cfg is not None else load_config()


def _emd_cfg(cfg: dict) -> dict:
    """config["physics"]["emd"] with safe defaults if the block is absent."""
    base = {
        "max_imfs": 6, "max_sift": 10, "sd_thresh": 0.2,
        "ensembles": 30, "noise_std": 0.2,
    }
    try:
        base.update(cfg["physics"]["emd"])
    except (KeyError, TypeError):
        pass
    return base


def _extrema(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Interior indices of local maxima and minima of x (strict turning points)."""
    d = np.diff(x)
    idx = np.arange(1, len(x) - 1)
    # a turning point: slope before and after have opposite sign
    maxima = idx[(d[:-1] > 0) & (d[1:] <= 0)]
    minima = idx[(d[:-1] < 0) & (d[1:] >= 0)]
    return maxima, minima


def _envelope(t: np.ndarray, ext: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Cubic-spline envelope through the extrema in `ext`, endpoints anchored."""
    n = len(x)
    xs = np.concatenate(([0], ext, [n - 1]))
    # guard against a duplicated boundary index (extremum exactly at an end)
    xs, keep = np.unique(xs, return_index=True)
    ys = x[xs]
    return CubicSpline(xs, ys)(t)


def _sift_once(h: np.ndarray, t: np.ndarray):
    """One sift: subtract the mean of the upper/lower extrema envelopes.
    Returns the sifted signal, or None when there are too few extrema."""
    maxima, minima = _extrema(h)
    if len(maxima) < 2 or len(minima) < 2:
        return None
    upper = _envelope(t, maxima, h)
    lower = _envelope(t, minima, h)
    return h - 0.5 * (upper + lower)


def emd(
    signal: np.ndarray,
    *,
    max_imfs: int | None = None,
    max_sift: int | None = None,
    sd_thresh: float | None = None,
    cfg: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Decompose `signal` into IMFs + a residue (see module docstring).

    Returns (imfs, residue) where imfs has shape (k, N) ordered high to low
    frequency and residue has shape (N,). k may be 0 for a monotonic input.
    """
    c = _resolve_cfg(cfg)
    ec = _emd_cfg(c)
    max_imfs = int(ec["max_imfs"] if max_imfs is None else max_imfs)
    max_sift = int(ec["max_sift"] if max_sift is None else max_sift)
    sd_thresh = float(ec["sd_thresh"] if sd_thresh is None else sd_thresh)

    x = np.asarray(signal, dtype=np.float64)
    x = x - x.mean()
    n = len(x)
    t = np.arange(n, dtype=np.float64)

    imfs: list[np.ndarray] = []
    residue = x.copy()
    for _ in range(max_imfs):
        if _sift_once(residue, t) is None:
            break                      # residue is monotonic -> it is the trend
        h = residue.copy()
        for _s in range(max_sift):
            sifted = _sift_once(h, t)
            if sifted is None:
                break
            denom = float(np.sum(h * h)) + 1e-12
            sd = float(np.sum((h - sifted) ** 2)) / denom
            h = sifted
            if sd < sd_thresh:
                break
        imfs.append(h)
        residue = residue - h
    return np.asarray(imfs), residue


def eemd(
    signal: np.ndarray,
    fs: float,
    *,
    ensembles: int | None = None,
    noise_std: float | None = None,
    max_imfs: int | None = None,
    seed: int | None = 0,
    cfg: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Ensemble EMD: average IMFs over `ensembles` noise realisations.

    Added noise has std = noise_std * std(signal). IMFs from each realisation
    are summed index by index and divided by the ensemble count; trailing IMFs
    present in only some realisations are averaged over the realisations that
    produced them. Returns (imfs, residue) like emd().
    """
    c = _resolve_cfg(cfg)
    ec = _emd_cfg(c)
    ensembles = int(ec["ensembles"] if ensembles is None else ensembles)
    noise_std = float(ec["noise_std"] if noise_std is None else noise_std)
    max_imfs = int(ec["max_imfs"] if max_imfs is None else max_imfs)

    x = np.asarray(signal, dtype=np.float64)
    n = len(x)
    sd = float(np.std(x)) or 1.0
    rng = np.random.default_rng(seed)

    acc = np.zeros((max_imfs, n), dtype=np.float64)
    counts = np.zeros(max_imfs, dtype=np.float64)
    for _ in range(max(1, ensembles)):
        trial = x + noise_std * sd * rng.standard_normal(n)
        imfs, _res = emd(trial, max_imfs=max_imfs, cfg=c)
        for i in range(min(len(imfs), max_imfs)):
            acc[i] += imfs[i]
            counts[i] += 1.0

    keep = counts > 0
    avg = acc[keep] / counts[keep][:, None]
    residue = x - avg.sum(axis=0) if len(avg) else x.copy()
    return avg, residue


def imf_features(imfs: np.ndarray, fs: float) -> list[dict]:
    """Per-IMF descriptors used to rank and label the modes.

    energy_frac : share of total IMF energy (sum of squares)
    kurtosis    : impulsiveness (a bearing-fault carrier IMF spikes here)
    freq_hz     : mean frequency from the zero-crossing rate
                  (crossings / 2 / duration), a robust band centre for an IMF.
    """
    imfs = np.asarray(imfs, dtype=np.float64)
    if imfs.ndim != 2 or imfs.shape[0] == 0:
        return []
    n = imfs.shape[1]
    dur = n / float(fs) if fs > 0 else 1.0
    energies = np.sum(imfs * imfs, axis=1)
    total = float(np.sum(energies)) or 1.0
    out: list[dict] = []
    for i, imf in enumerate(imfs):
        std = float(np.std(imf))
        if std > 0:
            z = imf / std
            kurt = float(np.mean(z ** 4) - 3.0)            # excess kurtosis
        else:
            kurt = 0.0
        crossings = int(np.sum(np.abs(np.diff(np.signbit(imf)))))
        freq_hz = (crossings / 2.0) / dur if dur > 0 else 0.0
        out.append({
            "index": i + 1,
            "energy": float(energies[i]),
            "energy_frac": float(energies[i] / total),
            "kurtosis": kurt,
            "freq_hz": float(freq_hz),
        })
    return out


# ---------------------------------------------------------------------------
# __main__ demonstration block (ASCII-only output)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("physics.emd -- EMD / EEMD intrinsic mode functions")
    print("=" * 60)

    if len(sys.argv) > 1:
        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
        c = load_config()
        rec = load_oros(sys.argv[1], verbose=False)
        acc = rec.channel(c["routing"]["model"][0])
        model_fs = float(c["resample"]["model_fs"])
        sig = resample_signal(acc, rec.fs, model_fs, verbose=False)
        sig = sig[: min(len(sig), 4096)]
        print(f"\nfile: {sys.argv[1]}  ({len(sig)} samples @ {model_fs:.0f} Hz)")
        imfs, res = eemd(sig, model_fs, cfg=c)
    else:
        FS = 51200.0
        n = 4096
        t = np.arange(n) / FS
        rng = np.random.default_rng(0)
        # 3 kHz resonance pulsed at 120 Hz (a BPFO-like impact train) + 30 Hz shaft
        impacts = (np.mod(np.arange(n), int(FS / 120.0)) < 4).astype(float)
        ring = impacts * np.sin(2 * np.pi * 3000.0 * t) * np.exp(
            -np.mod(np.arange(n), int(FS / 120.0)) / 60.0)
        sig = ring + 0.6 * np.sin(2 * np.pi * 30.0 * t) + 0.05 * rng.standard_normal(n)
        print(f"\nsynthetic: 3 kHz ring pulsed 120 Hz + 30 Hz shaft ({n} samples)")
        imfs, res = eemd(sig, FS)

    feats = imf_features(imfs, 51200.0)
    print(f"\n  {len(imfs)} IMFs extracted:")
    for f in feats:
        print(f"    IMF{f['index']}: ~{f['freq_hz']:8.1f} Hz  "
              f"energy {100.0 * f['energy_frac']:5.1f}%  "
              f"kurtosis {f['kurtosis']:7.2f}")
    if feats:
        top = max(feats, key=lambda f: f["kurtosis"])
        print(f"\n  most impulsive: IMF{top['index']} "
              f"(~{top['freq_hz']:.0f} Hz) -- the fault-carrier candidate")

    print("\n" + "=" * 60)
    print("Done.")
    print("=" * 60)
