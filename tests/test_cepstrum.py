"""
tests/test_cepstrum.py -- Unit tests for physics/cepstrum.py.

Run from repo root:
    python -m unittest tests.test_cepstrum

Coverage:
  1. Real cepstrum of a repetitive-impact signal (impacts at F0 ringing a
     resonance -- what a BPFO defect produces) shows its strongest in-window
     peak at quefrency 1/F0.
  2. detect_rahmonics confirms a series at F0 (fundamental + rahmonics).
  3. power_cepstrum == 2 x real_cepstrum (log|X|^2 = 2 log|X|).
  4. Quefrency axis: spacing exactly 1/fs; capped at max_quefrency_s.
  5. White noise: (almost) no confirmed rahmonic series.

Impacts are placed with FRACTIONAL-DELAY interpolation (energy split between
adjacent samples). Integer rounding would quantize the 586.48-sample period to
an alternating 586/587 pattern -- a real period-2 component that the cepstrum
would honestly detect at F0/2, which physical bearings do not have.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from physics.cepstrum import detect_rahmonics, power_cepstrum, real_cepstrum

FS = 51200.0
DUR = 2.0
F0 = 87.3          # impact rate -> quefrency peak at 11.455 ms


def _impact_signal(f_impact: float = F0, f_res: float = 3300.0,
                   tau: float = 0.0008, noise: float = 0.1,
                   fs: float = FS, dur: float = DUR, seed: int = 0) -> np.ndarray:
    """Impacts at f_impact ringing a resonance + noise (fractional-delay)."""
    rng = np.random.default_rng(seed)
    n = int(fs * dur)
    period = fs / f_impact
    imp = np.zeros(n)
    pos = period
    while pos < n - 1:
        i = int(pos)
        frac = pos - i
        imp[i] += 1.0 - frac
        imp[i + 1] += frac
        pos += period
    t_k = np.arange(int(0.005 * fs)) / fs
    kernel = np.exp(-t_k / tau) * np.sin(2 * math.pi * f_res * t_k)
    return np.convolve(imp, kernel)[:n] + noise * rng.standard_normal(n)


class TestRealCepstrum(unittest.TestCase):
    """Repetitive impacts -> quefrency peak at the impact period."""

    def test_peak_at_impact_period(self):
        sig = _impact_signal()
        q, c = real_cepstrum(sig, FS)
        # Search away from the very low quefrency (transfer-path) region.
        mask = (q >= 0.005) & (q <= 0.020)
        q_peak = float(q[mask][np.argmax(np.abs(c[mask]))])
        expected = 1.0 / F0
        self.assertLess(abs(q_peak - expected) / expected, 0.02)

    def test_quefrency_axis(self):
        sig = _impact_signal(dur=1.0)
        q, c = real_cepstrum(sig, FS, max_quefrency_s=0.1)
        self.assertAlmostEqual(float(q[1] - q[0]), 1.0 / FS, places=12)
        self.assertLessEqual(float(q[-1]), 0.1 + 1.0 / FS)
        self.assertEqual(len(q), len(c))


class TestPowerCepstrum(unittest.TestCase):
    """power_cepstrum is exactly twice the real cepstrum."""

    def test_factor_two(self):
        sig = _impact_signal(dur=1.0)
        _, cr = real_cepstrum(sig, FS)
        _, cp = power_cepstrum(sig, FS)
        self.assertTrue(np.allclose(cp, 2.0 * cr))


class TestDetectRahmonics(unittest.TestCase):
    """Rahmonic-series confirmation at the impact rate."""

    def test_confirmed_series_at_f0(self):
        sig = _impact_signal()
        q, c = real_cepstrum(sig, FS)
        series = detect_rahmonics(q, c)
        confirmed = [s for s in series if s["confirmed"]]
        self.assertTrue(confirmed, "no confirmed rahmonic series found")
        hits = [s for s in confirmed if abs(s["frequency_hz"] - F0) <= 0.02 * F0]
        self.assertTrue(hits, f"no confirmed series near {F0} Hz: "
                              f"{[round(s['frequency_hz'], 2) for s in confirmed]}")
        self.assertGreaterEqual(len(hits[0]["rahmonic_orders"]), 1)

    def test_noise_only_no_confirmed_series(self):
        rng = np.random.default_rng(3)
        sig = rng.standard_normal(int(FS * DUR))
        q, c = real_cepstrum(sig, FS)
        confirmed = [s for s in detect_rahmonics(q, c) if s["confirmed"]]
        # White noise has no periodic spectral structure; allow at most a
        # rare coincidental pair, never a series population.
        self.assertLessEqual(len(confirmed), 2)


if __name__ == "__main__":
    unittest.main()
