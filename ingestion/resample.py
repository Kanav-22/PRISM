"""
resample.py - reconcile any source sampling rate to the configured model_fs.

Config-driven (cross-cutting rule #1): the target rate is config['resample']
['model_fs']. The exact up/down integer ratio is derived from the two rates by
gcd, so nothing is hardcoded - changing model_fs in config flips the whole
pipeline. Uses scipy.signal.resample_poly (polyphase, anti-aliased, exact ratio).

ASCII-only console output (rule #5 / #4 in guide section 9).
"""
from __future__ import annotations

from math import gcd

import numpy as np
from scipy.signal import resample_poly

from config import load_config


def compute_ratio(source_fs: float, target_fs: float) -> tuple[int, int]:
    """Return the exact (up, down) integer ratio for source_fs -> target_fs.

    Example: 48000 -> 51200 gives (16, 15); 25600 -> 51200 gives (2, 1).
    """
    s = int(round(source_fs))
    t = int(round(target_fs))
    if s <= 0 or t <= 0:
        raise ValueError(f"sampling rates must be positive (got {source_fs}, {target_fs})")
    g = gcd(s, t)
    up = t // g     # multiply by up
    down = s // g   # then decimate by down
    return up, down


def resample_signal(
    signal: np.ndarray,
    source_fs: float,
    target_fs: float | None = None,
    *,
    verbose: bool = True,
) -> np.ndarray:
    """Resample a 1-D signal from source_fs to target_fs (default: model_fs).

    Returns float32. If source_fs == target_fs the signal is returned unchanged
    (as float32). The exact integer ratio is computed by compute_ratio().
    """
    if target_fs is None:
        target_fs = float(load_config()["resample"]["model_fs"])

    signal = np.asarray(signal, dtype=np.float64).ravel()

    if int(round(source_fs)) == int(round(target_fs)):
        if verbose:
            print(f"[resample] source already at {target_fs:.0f} Hz -> no resampling")
        return signal.astype(np.float32)

    up, down = compute_ratio(source_fs, target_fs)
    out = resample_poly(signal, up, down).astype(np.float32)
    if verbose:
        print(
            f"[resample] {source_fs:.0f} Hz -> {target_fs:.0f} Hz "
            f"(x{up}/{down})  {len(signal):,} -> {len(out):,} samples"
        )
    return out


if __name__ == "__main__":
    # Quick self-check using config's model_fs.
    cfg = load_config()
    tgt = cfg["resample"]["model_fs"]
    for src in (25600, 48000, 12000):
        up, down = compute_ratio(src, tgt)
        print(f"[resample] {src} -> {tgt} = x{up}/{down}  "
              f"(check: {src} * {up} / {down} = {src * up / down:.0f})")
