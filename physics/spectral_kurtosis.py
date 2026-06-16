"""
physics/spectral_kurtosis.py -- Spectral kurtosis: per-frequency impulsiveness.

Public API (consumed by physics/diagnose.py):
  spectral_kurtosis(signal, fs, *, nperseg=None, noverlap=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (freqs_hz, sk)

  impulsive_bands(freqs, sk, *, threshold=None, cfg=None) -> list[dict]
      [{"low_hz", "high_hz", "center_hz", "max_sk", "mean_sk", "n_bins"}, ...]
      Contiguous frequency bands where SK exceeds the threshold, sorted by
      max_sk descending.

Method (Antoni 2006, "The spectral kurtosis: a useful tool for characterising
non-stationary signals"): the STFT-based estimator
    SK(f) = <|X(t,f)|^4>_t / <|X(t,f)|^2>_t^2  -  2
where X(t,f) is the short-time Fourier transform and <.>_t averages over time
frames. For each frequency bin: stationary Gaussian noise -> SK ~ 0, a pure
deterministic tone -> SK -> -1, repetitive transients (bearing impacts
ringing a resonance) -> SK strongly positive. The SK map shows WHICH
frequency bands carry impulsive energy -- the frequency-resolved complement
of the kurtogram's band search, and the map a frontend can render directly.

DC and Nyquist STFT rows are real-valued; for Gaussian noise their moment
ratio is 3 rather than 2, so an extra 1 is subtracted from those two bins to
keep the zero-baseline convention across the whole axis.

All parameters (nperseg, overlap, threshold) come from
config["physics"]["spectral_kurtosis"]; caller overrides are accepted.
ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import stft

from config import load_config

# Minimum STFT frames for a usable 4th-moment estimate (numerical-validity
# guard, not a physics threshold; estimator std ~ 2/sqrt(n_frames)).
_MIN_FRAMES = 4


def _resolve_cfg(cfg: dict | None) -> dict:
    """Return the loaded config, using the caller's dict if supplied."""
    return cfg if cfg is not None else load_config()


def spectral_kurtosis(
    signal: np.ndarray,
    fs: float,
    *,
    nperseg: int | None = None,
    noverlap: int | None = None,
    cfg: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Estimate SK(f) over the full band via the STFT.

    Parameters
    ----------
    signal : array_like, shape (N,)
        Input time-domain signal (e.g. accelerometer, m/s^2).
    fs : float
        Sampling frequency in Hz.
    nperseg : int, optional
        STFT segment length (frequency resolution = fs / nperseg).
        Default: config["physics"]["spectral_kurtosis"]["nperseg"].
    noverlap : int, optional
        STFT overlap in samples.
        Default: nperseg * config["physics"]["spectral_kurtosis"]["noverlap_frac"].
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    freqs_hz : ndarray, shape (nperseg//2 + 1,)
        Frequency axis in Hz.
    sk : ndarray, same shape
        Spectral kurtosis per bin (0-baseline convention; see module docstring).

    Raises
    ------
    ValueError
        If the signal yields fewer than 4 STFT frames (estimate unreliable).
    """
    c = _resolve_cfg(cfg)
    scfg = c["physics"]["spectral_kurtosis"]
    nperseg = int(nperseg) if nperseg is not None else int(scfg["nperseg"])
    if noverlap is None:
        noverlap = int(nperseg * float(scfg["noverlap_frac"]))

    x = np.asarray(signal, dtype=np.float64)
    x = x - x.mean()

    freqs, _t, Z = stft(x, fs=fs, window="hann", nperseg=nperseg,
                        noverlap=noverlap, boundary=None, padded=False)
    n_frames = Z.shape[1]
    if n_frames < _MIN_FRAMES:
        raise ValueError(
            f"spectral_kurtosis: only {n_frames} STFT frame(s) from {len(x)} "
            f"samples with nperseg={nperseg}; need >= {_MIN_FRAMES}")

    a2 = np.abs(Z) ** 2
    p2 = a2.mean(axis=1)
    p4 = (a2 ** 2).mean(axis=1)
    sk = np.zeros_like(p2)
    nz = p2 > 0.0
    sk[nz] = p4[nz] / (p2[nz] ** 2) - 2.0

    # Real-valued DC/Nyquist rows: Gaussian moment ratio is 3, not 2.
    sk[0] -= 1.0
    if nperseg % 2 == 0:
        sk[-1] -= 1.0

    return freqs, sk


def impulsive_bands(
    freqs: np.ndarray,
    sk: np.ndarray,
    *,
    threshold: float | None = None,
    cfg: dict | None = None,
) -> list[dict]:
    """Group contiguous SK-above-threshold bins into impulsive bands.

    Parameters
    ----------
    freqs, sk : ndarray
        As returned by spectral_kurtosis.
    threshold : float, optional
        SK level above which a bin counts as impulsive.
        Default: config["physics"]["spectral_kurtosis"]["threshold"].
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    list of dict, sorted by max_sk descending:
      low_hz / high_hz : band edges (bin centers of the run's ends)
      center_hz        : midpoint
      max_sk / mean_sk : SK statistics inside the band
      n_bins           : run length in STFT bins
    """
    c = _resolve_cfg(cfg)
    if threshold is None:
        threshold = float(c["physics"]["spectral_kurtosis"]["threshold"])

    freqs = np.asarray(freqs, dtype=np.float64)
    sk = np.asarray(sk, dtype=np.float64)
    above = sk > threshold

    bands: list[dict] = []
    i, n = 0, len(above)
    while i < n:
        if not above[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and above[j + 1]:
            j += 1
        run = sk[i:j + 1]
        bands.append({
            "low_hz": float(freqs[i]),
            "high_hz": float(freqs[j]),
            "center_hz": float(0.5 * (freqs[i] + freqs[j])),
            "max_sk": float(run.max()),
            "mean_sk": float(run.mean()),
            "n_bins": int(j - i + 1),
        })
        i = j + 1

    bands.sort(key=lambda b: -b["max_sk"])
    return bands


# ---------------------------------------------------------------------------
# __main__ demonstration block (ASCII-only output)
# ---------------------------------------------------------------------------

def _print_bands(bands: list[dict], threshold: float) -> None:
    if not bands:
        print(f"  (no bands above SK threshold {threshold})")
    for b in bands[:6]:
        print(f"  {b['low_hz']:8.1f} - {b['high_hz']:8.1f} Hz  "
              f"max_sk={b['max_sk']:7.2f}  mean_sk={b['mean_sk']:6.2f}  "
              f"({b['n_bins']} bins)")


if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("physics.spectral_kurtosis -- SK impulsiveness map")
    print("=" * 60)

    c = load_config()
    thr = float(c["physics"]["spectral_kurtosis"]["threshold"])

    if len(sys.argv) > 1:
        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
        rec = load_oros(sys.argv[1], verbose=False)
        acc = rec.channel(c["routing"]["model"][0])
        model_fs = float(c["resample"]["model_fs"])
        sig = resample_signal(acc, rec.fs, model_fs, verbose=False)
        print(f"\nfile: {sys.argv[1]}")
        f, sk = spectral_kurtosis(sig, model_fs, cfg=c)
        print(f"  {len(f)} bins, resolution {f[1] - f[0]:.1f} Hz, "
              f"max SK {sk.max():.2f} at {f[int(np.argmax(sk))]:.1f} Hz")
        _print_bands(impulsive_bands(f, sk, cfg=c), thr)
    else:
        # Synthetic demo: impacts ringing a 3300 Hz resonance + shaft tone +
        # noise. SK must light up around the resonance only.
        rng = np.random.default_rng(42)
        FS = 51200.0
        DUR = 4.0
        F_IMPACT = 87.3
        F_RES = 3300.0
        TAU = 0.0008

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
        f, sk = spectral_kurtosis(sig, FS)
        print(f"  {len(f)} bins, resolution {f[1] - f[0]:.1f} Hz, "
              f"max SK {sk.max():.2f} at {f[int(np.argmax(sk))]:.1f} Hz")
        _print_bands(impulsive_bands(f, sk), thr)
        print(f"\n  (expected: impulsive band around {F_RES} Hz, "
              f"nothing at the 33.4 Hz tone)")

    print("\n" + "=" * 60)
    print("Done.")
    print("=" * 60)
