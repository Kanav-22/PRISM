"""
tests/test_spectral_kurtosis.py -- Unit tests for physics/spectral_kurtosis.py.

Run from repo root:
    python -m unittest tests.test_spectral_kurtosis

Coverage:
  1. Impacts ringing a known resonance: SK is strongly positive at the
     resonance and near zero far from it.
  2. Pure Gaussian noise: SK ~ 0 across the axis.
  3. impulsive_bands: the top band contains the resonance; noise yields no
     (or only spurious narrow) bands.
  4. Too-short signal raises ValueError.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from physics.spectral_kurtosis import impulsive_bands, spectral_kurtosis

FS = 51200.0
DUR = 2.0
F_RES = 3300.0


def _impact_signal(f_impact: float = 87.3, f_res: float = F_RES,
                   tau: float = 0.0008, noise: float = 0.1,
                   fs: float = FS, dur: float = DUR, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(fs * dur)
    period = fs / f_impact
    imp = np.zeros(n)
    pos = period
    while pos < n - 1:        # fractional-delay placement (no period quantization)
        i = int(pos)
        frac = pos - i
        imp[i] += 1.0 - frac
        imp[i + 1] += frac
        pos += period
    t_k = np.arange(int(0.005 * fs)) / fs
    kernel = np.exp(-t_k / tau) * np.sin(2 * math.pi * f_res * t_k)
    return np.convolve(imp, kernel)[:n] + noise * rng.standard_normal(n)


class TestSpectralKurtosis(unittest.TestCase):
    """SK lights up at the impact-excited resonance only."""

    def test_high_sk_at_resonance(self):
        sig = _impact_signal()
        f, sk = spectral_kurtosis(sig, FS)
        sk_res = float(sk[np.argmin(np.abs(f - F_RES))])
        self.assertGreater(sk_res, 1.0)

    def test_low_sk_far_from_resonance(self):
        sig = _impact_signal()
        f, sk = spectral_kurtosis(sig, FS)
        sk_far = float(sk[np.argmin(np.abs(f - 15000.0))])
        self.assertLess(abs(sk_far), 0.5)

    def test_noise_sk_near_zero(self):
        rng = np.random.default_rng(2)
        sig = rng.standard_normal(int(FS * DUR))
        f, sk = spectral_kurtosis(sig, FS)
        self.assertLess(float(np.max(np.abs(sk))), 0.5)

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            spectral_kurtosis(np.zeros(64), FS, nperseg=256)


class TestImpulsiveBands(unittest.TestCase):
    """Contiguous SK runs are grouped and ranked."""

    def test_top_band_contains_resonance(self):
        sig = _impact_signal()
        f, sk = spectral_kurtosis(sig, FS)
        bands = impulsive_bands(f, sk)
        self.assertTrue(bands, "no impulsive bands found")
        top = bands[0]
        self.assertLessEqual(top["low_hz"], F_RES)
        self.assertGreaterEqual(top["high_hz"], F_RES)

    def test_band_fields_consistent(self):
        sig = _impact_signal()
        f, sk = spectral_kurtosis(sig, FS)
        for b in impulsive_bands(f, sk):
            self.assertLessEqual(b["low_hz"], b["high_hz"])
            self.assertAlmostEqual(b["center_hz"],
                                   0.5 * (b["low_hz"] + b["high_hz"]), places=6)
            self.assertGreaterEqual(b["max_sk"], b["mean_sk"])

    def test_noise_no_strong_bands(self):
        rng = np.random.default_rng(2)
        sig = rng.standard_normal(int(FS * DUR))
        f, sk = spectral_kurtosis(sig, FS)
        self.assertEqual(impulsive_bands(f, sk), [])


if __name__ == "__main__":
    unittest.main()
