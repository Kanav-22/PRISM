"""features.py - hand-crafted vibration features for the CLASSICAL ML baselines.

The deep models (transformer/cnn1d/tcn) consume the raw per-window-normalized
waveform. To give the classical models (RandomForest, SVM, KNN, gradient boosting,
...) a fair, physically-meaningful chance, we extract the standard bearing
diagnostic feature set from the SAME windows the deep models see:

  - time-domain statistics + dimensionless shape factors (crest/impulse/...)
  - spectral shape descriptors (centroid/spread/entropy/flatness/rolloff)
  - octave-style FFT band energies
  - Hilbert envelope-spectrum band energies (the bearing-fault tell-tale)

This mirrors the feature engineering a classical condition-monitoring pipeline
would use, so the comparison is "best classical vs the model", not a straw man.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import hilbert
from scipy.stats import kurtosis, skew

EPS = 1e-12

FFT_BANDS = 8       # number of equal FFT sub-bands
ENV_BANDS = 8       # number of low-freq envelope-spectrum sub-bands
ENV_MAX_HZ = 1000.0 # envelope spectrum is informative for bearing combs < ~1 kHz


def _time_features(x: np.ndarray) -> list[float]:
    ax = np.abs(x)
    rms = float(np.sqrt(np.mean(x * x)) + EPS)
    peak = float(np.max(ax) + EPS)
    mean_abs = float(np.mean(ax) + EPS)
    sqrt_mean = float(np.mean(np.sqrt(ax)) ** 2 + EPS)
    p2p = float(np.max(x) - np.min(x))
    zcr = float(np.mean(np.abs(np.diff(np.sign(x))) > 0))
    return [
        float(np.mean(x)), float(np.std(x)), rms, peak, p2p,
        float(skew(x)), float(kurtosis(x)),               # shape of distribution
        peak / rms,                                       # crest factor
        rms / mean_abs,                                   # shape factor
        peak / mean_abs,                                  # impulse factor
        peak / sqrt_mean,                                 # clearance factor
        zcr,                                              # zero-crossing rate
        float(np.sum(x * x)),                             # energy
    ]


def _spectral_features(x: np.ndarray, fs: float) -> list[float]:
    n = len(x)
    mag = np.abs(np.fft.rfft(x * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    p = mag * mag
    psum = float(np.sum(p) + EPS)
    pn = p / psum
    centroid = float(np.sum(freqs * pn))
    spread = float(np.sqrt(np.sum(((freqs - centroid) ** 2) * pn)))
    entropy = float(-np.sum(pn * np.log(pn + EPS)) / np.log(len(pn) + EPS))
    gmean = float(np.exp(np.mean(np.log(mag + EPS))))
    amean = float(np.mean(mag) + EPS)
    flatness = gmean / amean
    cumsum = np.cumsum(p)
    rolloff_idx = int(np.searchsorted(cumsum, 0.85 * cumsum[-1]))
    rolloff = float(freqs[min(rolloff_idx, len(freqs) - 1)])
    peak_idx = int(np.argmax(mag))
    feats = [centroid, spread, entropy, flatness, rolloff,
             float(freqs[peak_idx]), float(mag[peak_idx] / (amean + EPS))]
    # equal FFT band relative energies
    edges = np.linspace(0, len(p), FFT_BANDS + 1).astype(int)
    for i in range(FFT_BANDS):
        feats.append(float(np.sum(p[edges[i]:edges[i + 1]]) / psum))
    return feats


def _envelope_features(x: np.ndarray, fs: float) -> list[float]:
    env = np.abs(hilbert(x))
    env = env - np.mean(env)
    n = len(env)
    mag = np.abs(np.fft.rfft(env * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    keep = freqs <= ENV_MAX_HZ
    mag, freqs = mag[keep], freqs[keep]
    p = mag * mag
    psum = float(np.sum(p) + EPS)
    feats = []
    edges = np.linspace(0, len(p), ENV_BANDS + 1).astype(int)
    for i in range(ENV_BANDS):
        feats.append(float(np.sum(p[edges[i]:edges[i + 1]]) / psum))
    feats.append(float(kurtosis(env)))   # envelope impulsiveness
    return feats


def window_features(x: np.ndarray, fs: float) -> np.ndarray:
    """Feature vector for one window."""
    return np.array(
        _time_features(x) + _spectral_features(x, fs) + _envelope_features(x, fs),
        dtype=np.float64,
    )


def feature_matrix(X: np.ndarray, fs: float) -> np.ndarray:
    """(N, L) windows -> (N, F) feature matrix."""
    return np.vstack([window_features(X[i], fs) for i in range(len(X))])


def feature_names() -> list[str]:
    t = ["mean", "std", "rms", "peak", "p2p", "skew", "kurtosis", "crest",
         "shape", "impulse", "clearance", "zcr", "energy"]
    s = ["spec_centroid", "spec_spread", "spec_entropy", "spec_flatness",
         "spec_rolloff", "peak_freq", "peak_prominence"]
    s += [f"fft_band{i}" for i in range(FFT_BANDS)]
    e = [f"env_band{i}" for i in range(ENV_BANDS)] + ["env_kurtosis"]
    return t + s + e
