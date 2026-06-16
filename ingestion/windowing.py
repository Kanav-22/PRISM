"""
windowing.py - slice a 1-D signal (the model channel) into normalized windows.

Guide rule 4.5: size the window by TIME (several shaft revolutions), not a fixed
sample count - at higher fs the same sample count covers fewer revolutions.
Defaults come from config['windowing']; window_size is a Phase-3 BENCHMARK choice.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np

from config import load_config


def window_size_for_revolutions(fs: float, rpm: float, n_revs: float) -> int:
    """Number of samples spanning `n_revs` shaft revolutions at `fs` and `rpm`.

    fr = rpm / 60 (Hz); one revolution = fs / fr samples.
    """
    if rpm <= 0:
        raise ValueError(f"rpm must be positive (got {rpm})")
    fr = rpm / 60.0
    return int(round(n_revs * fs / fr))


def revolutions_spanned(window_size: int, fs: float, rpm: float) -> float:
    """How many shaft revolutions a window of `window_size` samples spans."""
    fr = rpm / 60.0
    return (window_size / fs) * fr


def normalize_windows(windows: np.ndarray, method: str = "per_window") -> np.ndarray:
    """Normalize each window. 'per_window' = zero-mean, unit-std per window.

    'none' returns the input unchanged. Unknown methods raise.
    """
    if method in ("none", None):
        return windows.astype(np.float32)
    if method == "per_window":
        mean = windows.mean(axis=1, keepdims=True)
        std = windows.std(axis=1, keepdims=True)
        std = np.where(std < 1e-12, 1.0, std)   # guard against flat windows
        return ((windows - mean) / std).astype(np.float32)
    raise ValueError(f"unknown normalize method: {method!r}")


def make_windows(
    signal: np.ndarray,
    window_size: int | None = None,
    stride: int | None = None,
    *,
    normalize: str | None = None,
    fs: float | None = None,
    rpm: float | None = None,
    verbose: bool = True,
) -> np.ndarray:
    """Slide a window over a 1-D signal -> (n_windows, window_size) float32.

    Defaults (window_size, stride, normalize) come from config['windowing'].
    If fs and rpm are given, warns when each window spans fewer shaft revolutions
    than config['windowing']['min_revolutions'] (low fault tones unresolvable).
    """
    cfg = load_config()
    wcfg = cfg["windowing"]
    if window_size is None:
        window_size = int(wcfg["window_size"])
    if stride is None:
        stride = int(wcfg["stride"])
    if normalize is None:
        normalize = wcfg.get("normalize", "per_window")

    signal = np.asarray(signal, dtype=np.float32).ravel()
    n = len(signal)
    if n < window_size:
        model_fs = cfg["resample"]["model_fs"]
        raise ValueError(
            f"signal too short for one window: {n} samples (need >= {window_size}). "
            f"At {model_fs} Hz that is {window_size / model_fs:.3f}s; record a longer "
            f"session or reduce windowing.window_size in config."
        )

    if fs is not None and rpm is not None:
        revs = revolutions_spanned(window_size, fs, rpm)
        min_revs = float(wcfg.get("min_revolutions", 0))
        if revs < min_revs:
            print(
                f"[windowing] WARNING: window spans only {revs:.1f} shaft revs "
                f"(< min_revolutions={min_revs}); low fault tones may be unresolvable."
            )

    starts = range(0, n - window_size + 1, stride)
    windows = np.stack([signal[s:s + window_size] for s in starts]).astype(np.float32)
    windows = normalize_windows(windows, normalize)

    if verbose:
        print(
            f"[windowing] {n:,} samples -> {len(windows)} windows "
            f"of {window_size} (stride {stride}, normalize={normalize})"
        )
    return windows


if __name__ == "__main__":
    cfg = load_config()
    fs = cfg["resample"]["model_fs"]
    rpm = cfg["shaft"]["rpm"]
    ws = cfg["windowing"]["window_size"]
    print(f"[windowing] config window_size={ws} at {fs} Hz / {rpm} rpm "
          f"-> spans {revolutions_spanned(ws, fs, rpm):.1f} shaft revolutions")
