"""
tests/test_kurtogram.py -- Unit tests for physics/kurtogram.py.

Run from repo root:
    python -m unittest tests.test_kurtogram

Coverage:
  1. A repetitive-impact signal exciting a known resonance: the optimal band
     must overlap the resonance, even with a stronger pure shaft tone present.
  2. Pure Gaussian noise: no band shows strongly positive envelope kurtosis.
  3. Structural consistency: per-row array lengths match band counts, optimal
     band edges are consistent with center/bandwidth, optimal_band() agrees
     with fast_kurtogram()["optimal"].
  4. Too-short signal raises ValueError.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from physics.kurtogram import fast_kurtogram, optimal_band

FS = 51200.0
DUR = 2.0


def _impact_signal(f_impact: float = 87.3, f_res: float = 3300.0,
                   tau: float = 0.0008, tone_amp: float = 2.0,
                   noise: float = 0.1, fs: float = FS, dur: float = DUR,
                   seed: int = 0) -> np.ndarray:
    """Repetitive impacts ringing a resonance + shaft tone + Gaussian noise."""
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
    t = np.arange(n) / fs
    return (np.convolve(imp, kernel)[:n]
            + tone_amp * np.sin(2 * math.pi * 33.4 * t)
            + noise * rng.standard_normal(n))


class TestOptimalBand(unittest.TestCase):
    """The kurtogram must point at the impact-excited resonance band."""

    def test_optimal_band_overlaps_resonance(self):
        F_RES = 3300.0
        sig = _impact_signal(f_res=F_RES)
        opt = fast_kurtogram(sig, FS)["optimal"]
        # The ring-down bandwidth is ~1/(pi*tau) ~ 400 Hz; allow the optimal
        # band to sit anywhere on the resonance, not exactly centered.
        self.assertLess(opt["low_hz"], F_RES + 500.0)
        self.assertGreater(opt["high_hz"], F_RES - 500.0)
        self.assertGreater(opt["kurtosis"], 1.0)

    def test_tone_band_not_selected(self):
        """The strong 33.4 Hz tone (kurtosis -> -1) must never win."""
        sig = _impact_signal()
        opt = fast_kurtogram(sig, FS)["optimal"]
        self.assertGreater(opt["low_hz"], 100.0)


class TestNoise(unittest.TestCase):
    """Stationary Gaussian noise -> envelope kurtosis ~ 0 in every band."""

    def test_noise_low_kurtosis(self):
        rng = np.random.default_rng(1)
        sig = rng.standard_normal(int(FS * DUR))
        res = fast_kurtogram(sig, FS, max_level=5)
        self.assertLess(res["optimal"]["kurtosis"], 1.0)


class TestStructure(unittest.TestCase):
    """Output contract consistency."""

    def test_shapes_and_edges(self):
        sig = _impact_signal()
        res = fast_kurtogram(sig, FS)
        self.assertEqual(len(res["nbands"]), len(res["kurtosis"]))
        for nb, kvals, cvals in zip(res["nbands"], res["kurtosis"],
                                    res["freq_centers"]):
            self.assertEqual(len(kvals), nb)
            self.assertEqual(len(cvals), nb)
        o = res["optimal"]
        self.assertAlmostEqual(o["center_hz"],
                               0.5 * (o["low_hz"] + o["high_hz"]), places=6)
        self.assertAlmostEqual(o["bandwidth_hz"],
                               o["high_hz"] - o["low_hz"], places=6)

    def test_optimal_band_helper_agrees(self):
        sig = _impact_signal()
        self.assertEqual(optimal_band(sig, FS),
                         fast_kurtogram(sig, FS)["optimal"])

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            fast_kurtogram(np.zeros(16), FS)


if __name__ == "__main__":
    unittest.main()
