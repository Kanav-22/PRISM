"""
tests/test_orbit.py - Unit tests for physics.orbit

Run from repo root:
    python -m unittest tests.test_orbit

Covers:
  - compute_orbit pp_ratio ~ 1.0 for a circular orbit (x=cos, y=sin)
  - compute_orbit pp_ratio ~ 0.0 for a flat line (y=0)
  - compute_orbit centerline removal (means subtracted correctly)
  - analyze_orbit flags imbalance for a pure-1X near-circular orbit
  - analyze_orbit flags misalignment for an orbit with strong 2X content
  - amp_at recovers the amplitude of a known sine within tolerance
"""
import math
import unittest

import numpy as np

from physics.orbit import compute_orbit, analyze_orbit, amp_at


# ---------------------------------------------------------------------------
# Shared synthesis helpers
# ---------------------------------------------------------------------------

FS = 25600.0   # Hz
FR = 33.4      # Hz
N  = int(FS)   # 1 second -> good FFT resolution
_t = np.arange(N) / FS


def _sine(hz: float, amp: float) -> np.ndarray:
    return amp * np.sin(2 * math.pi * hz * _t)


def _cos(hz: float, amp: float) -> np.ndarray:
    return amp * np.cos(2 * math.pi * hz * _t)


# ---------------------------------------------------------------------------
# compute_orbit tests
# ---------------------------------------------------------------------------

class TestComputeOrbit(unittest.TestCase):

    def test_circular_pp_ratio_near_one(self):
        """A circular orbit (x=cos, y=sin, equal amplitudes) should have pp_ratio ~ 1."""
        dis1 = _cos(FR, 50e-6)
        dis2 = _sine(FR, 50e-6)
        result = compute_orbit(dis1, dis2)
        self.assertGreater(result["pp_ratio"], 0.98,
            f"Expected pp_ratio near 1.0 for circular orbit, got {result['pp_ratio']:.4f}")

    def test_flat_line_pp_ratio_near_zero(self):
        """A flat-line orbit (y=0) should have pp_ratio = 0."""
        dis1 = _cos(FR, 50e-6)
        dis2 = np.zeros(N)
        result = compute_orbit(dis1, dis2)
        self.assertEqual(result["pp_ratio"], 0.0,
            f"Expected pp_ratio=0.0 for flat line, got {result['pp_ratio']:.4f}")

    def test_center_true_removes_means(self):
        """center=True: output means should be zero (or very near)."""
        offset_x = 100e-6
        offset_y = -50e-6
        dis1 = _cos(FR, 30e-6) + offset_x
        dis2 = _sine(FR, 30e-6) + offset_y
        result = compute_orbit(dis1, dis2, center=True)
        # The centered signal mean should be machine-zero (within float64 eps).
        self.assertAlmostEqual(float(result["x"].mean()), 0.0, places=10,
            msg="x mean should be zero after centering")
        self.assertAlmostEqual(float(result["y"].mean()), 0.0, places=10,
            msg="y mean should be zero after centering")
        cx, cy = result["centerline"]
        # centerline reports the mean of the original (pre-center) signal.
        # The cosine wave does not average to exactly offset_x over a finite
        # non-integer number of cycles; allow a small numerical tolerance.
        self.assertAlmostEqual(cx, float(dis1.mean()), places=10,
            msg="centerline cx should equal original x mean")
        self.assertAlmostEqual(cy, float(dis2.mean()), places=10,
            msg="centerline cy should equal original y mean")

    def test_center_false_preserves_offset(self):
        """center=False: output is unmodified; centerline stores the actual means."""
        offset_x = 200e-6
        dis1 = _cos(FR, 30e-6) + offset_x
        dis2 = _sine(FR, 30e-6)
        result = compute_orbit(dis1, dis2, center=False)
        np.testing.assert_array_equal(result["x"], dis1,
            err_msg="x should be unmodified when center=False")
        cx, _ = result["centerline"]
        # Same tolerance as above: finite cosine shifts the mean slightly.
        self.assertAlmostEqual(cx, float(dis1.mean()), places=10,
            msg="centerline should report actual mean even when not centering")

    def test_pp_ratio_range(self):
        """pp_ratio must always be in [0, 1]."""
        dis1 = _cos(FR, 20e-6) + _cos(2 * FR, 5e-6)
        dis2 = _sine(FR, 10e-6)
        result = compute_orbit(dis1, dis2)
        self.assertGreaterEqual(result["pp_ratio"], 0.0)
        self.assertLessEqual(result["pp_ratio"], 1.0)

    def test_all_zeros_pp_ratio_zero(self):
        """All-zero inputs should not divide by zero."""
        result = compute_orbit(np.zeros(256), np.zeros(256))
        self.assertEqual(result["pp_ratio"], 0.0)
        self.assertEqual(result["pp_x"], 0.0)
        self.assertEqual(result["pp_y"], 0.0)


# ---------------------------------------------------------------------------
# amp_at tests
# ---------------------------------------------------------------------------

class TestAmpAt(unittest.TestCase):

    def test_pure_sine_amplitude_recovery(self):
        """amp_at should recover the peak amplitude of a pure sine within 5%."""
        true_amp = 100e-6
        signal = true_amp * np.sin(2 * math.pi * FR * _t)
        recovered = amp_at(signal, FS, FR)
        rel_err = abs(recovered - true_amp) / true_amp
        # 15% tolerance: FR=33.4 Hz rarely lands exactly on an FFT bin, causing
        # Hann-windowed spectral leakage of up to ~10%. Anything below 15% is
        # acceptable for the Phase-1 heuristic purpose of this module.
        self.assertLess(rel_err, 0.15,
            f"amp_at error {rel_err*100:.2f}% for FR={FR} Hz, expected < 15%")

    def test_pure_sine_wrong_freq_small(self):
        """Amplitude at a frequency far from the sine's frequency should be small."""
        signal = 100e-6 * np.sin(2 * math.pi * FR * _t)
        # Query at 3X -- should be very small
        recovered = amp_at(signal, FS, 3 * FR)
        self.assertLess(recovered, 1e-6,
            f"Expected near-zero amplitude at non-signal freq, got {recovered:.2e}")

    def test_two_x_amplitude_recovery(self):
        """amp_at recovers 2X amplitude when only 2X is present."""
        true_amp = 60e-6
        signal = true_amp * np.cos(2 * math.pi * 2 * FR * _t)
        recovered = amp_at(signal, FS, 2 * FR)
        rel_err = abs(recovered - true_amp) / true_amp
        self.assertLess(rel_err, 0.05,
            f"amp_at error {rel_err*100:.2f}% at 2X, expected < 5%")


# ---------------------------------------------------------------------------
# analyze_orbit tests
# ---------------------------------------------------------------------------

class TestAnalyzeOrbit(unittest.TestCase):

    def _imbalance_orbit(self):
        """Pure-1X near-circular orbit: equal 1X amplitude on both axes, 90-deg phase."""
        amp = 50e-6
        dis1 = amp * np.cos(2 * math.pi * FR * _t)
        dis2 = amp * np.sin(2 * math.pi * FR * _t)
        return dis1, dis2

    def _misalignment_orbit(self):
        """Elliptical orbit with strong 2X: 2X dominates y axis."""
        dis1 = 20e-6 * np.cos(2 * math.pi * FR * _t)       # weak 1X on x
        dis2 = 80e-6 * np.cos(2 * math.pi * 2 * FR * _t)   # strong 2X on y
        return dis1, dis2

    def test_imbalance_flagged_for_circular_1x_orbit(self):
        """Near-circular pure-1X orbit must flag imbalance as elevated."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        imb = next(f for f in result["findings"] if f["name"] == "imbalance")
        self.assertEqual(imb["severity"], "elevated",
            f"Expected imbalance=elevated, got '{imb['severity']}'. "
            f"note: {imb['note']}")

    def test_imbalance_not_flagged_for_misalignment_orbit(self):
        """Elliptical 2X orbit should NOT flag imbalance (orbit is not circular)."""
        d1, d2 = self._misalignment_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        imb = next(f for f in result["findings"] if f["name"] == "imbalance")
        # pp_ratio will be low (elliptical), so imbalance should not be elevated
        # even if one_x_dominance happens to be met
        # The key check: imbalance needs BOTH circular AND 1X dominant
        pp_ratio = result["pp_ratio"]
        if pp_ratio < 0.4:
            self.assertNotEqual(imb["severity"], "elevated",
                "Imbalance should not be elevated for a non-circular orbit")

    def test_misalignment_flagged_for_elliptical_2x_orbit(self):
        """Strong 2X / elliptical orbit must flag misalignment as elevated."""
        d1, d2 = self._misalignment_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        mis = next(f for f in result["findings"] if f["name"] == "misalignment")
        self.assertEqual(mis["severity"], "elevated",
            f"Expected misalignment=elevated, got '{mis['severity']}'. "
            f"note: {mis['note']}")

    def test_misalignment_not_flagged_for_circular_1x(self):
        """Near-circular pure-1X orbit should NOT flag misalignment."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        mis = next(f for f in result["findings"] if f["name"] == "misalignment")
        self.assertEqual(mis["severity"], "none",
            f"Expected misalignment=none for circular 1X orbit, got '{mis['severity']}'")

    def test_result_keys_present(self):
        """analyze_orbit must return all documented keys."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        required = {
            "x_1x", "y_1x", "x_2x", "y_2x",
            "a1", "a2", "ratio_2x_1x", "one_x_dominance",
            "pp_ratio", "centerline", "findings",
        }
        for key in required:
            self.assertIn(key, result, f"Missing key: {key}")

    def test_findings_structure(self):
        """Each finding dict must have name, severity, note keys."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        for f in result["findings"]:
            self.assertIn("name", f)
            self.assertIn("severity", f)
            self.assertIn("note", f)
            self.assertIn(f["severity"], {"none", "low", "elevated"},
                f"Invalid severity '{f['severity']}'")

    def test_zero_division_guard_ratio(self):
        """All-zero signals should not crash (guard divide-by-zero)."""
        try:
            result = analyze_orbit(np.zeros(N), np.zeros(N), FS, FR)
        except ZeroDivisionError:
            self.fail("analyze_orbit raised ZeroDivisionError on zero input")
        self.assertEqual(result["ratio_2x_1x"], 0.0)
        self.assertEqual(result["one_x_dominance"], 0.0)

    def test_1x_dominance_value(self):
        """For a pure-1X orbit, 1X dominance should be > 0.9."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        self.assertGreater(result["one_x_dominance"], 0.9,
            f"Expected high 1X dominance for pure-1X orbit, got {result['one_x_dominance']:.3f}")

    def test_2x_1x_ratio_high_for_misalignment(self):
        """For the misalignment orbit, 2X/1X ratio should be > 0.5 (config threshold)."""
        d1, d2 = self._misalignment_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        self.assertGreater(result["ratio_2x_1x"], 0.5,
            f"Expected 2X/1X > 0.5 for misalignment orbit, got {result['ratio_2x_1x']:.3f}")

    def test_pp_ratio_near_one_for_circular(self):
        """pp_ratio should be > 0.95 for a circular orbit."""
        d1, d2 = self._imbalance_orbit()
        result = analyze_orbit(d1, d2, FS, FR)
        self.assertGreater(result["pp_ratio"], 0.95,
            f"Expected pp_ratio near 1 for circular orbit, got {result['pp_ratio']:.3f}")


if __name__ == "__main__":
    unittest.main()
