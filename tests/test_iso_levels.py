"""
tests/test_iso_levels.py - unit tests for physics/iso_levels.py

Run from repo root:
    python -m unittest tests.test_iso_levels

Coverage:
  - velocity_rms_mm_s: sine of known amplitude -> expected mm/s RMS (m/s -> mm/s)
  - velocity_rms_mm_s: DC removal (offset must not inflate AC RMS)
  - velocity_rms_mm_s: mm/s input path (no scaling)
  - iso_zone: zone A/B/C/D just below and just above each boundary (using config)
  - iso_zone: explicit boundary override (no config dependency)
  - assess_iso: end-to-end on synthetic signals landing in each zone
  - edge cases: empty signal, unknown unit, bad ndim
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from physics.iso_levels import assess_iso, iso_zone, velocity_rms_mm_s


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sine_m_s(target_rms_mm_s: float, n: int = 4096, freq_hz: float = 50.0) -> np.ndarray:
    """Return a pure sine (in m/s) whose AC RMS is target_rms_mm_s (mm/s).

    A sine of amplitude A has RMS = A / sqrt(2), so A = rms * sqrt(2).
    """
    amplitude_m_s = (target_rms_mm_s / 1000.0) * math.sqrt(2.0)
    t = np.linspace(0.0, 1.0, n, endpoint=False)
    return amplitude_m_s * np.sin(2.0 * math.pi * freq_hz * t)


# Fixed boundaries for tests that do not touch config, so they are deterministic
_FIXED_BOUNDARIES = {"A_B": 2.8, "B_C": 7.1, "C_D": 18.0}


class TestVelocityRmsMmS(unittest.TestCase):
    """Tests for velocity_rms_mm_s()."""

    def test_sine_rms_m_s_input(self):
        """Pure sine in m/s returns the correct RMS in mm/s."""
        for target in (1.0, 2.8, 5.0, 7.1, 12.0, 18.0, 25.0):
            with self.subTest(target=target):
                sig = _sine_m_s(target)
                result = velocity_rms_mm_s(sig, unit="m/s")
                # numpy RMS of a pure finite sine will be very close to A/sqrt(2)
                self.assertAlmostEqual(result, target, delta=target * 0.001,
                                       msg=f"Expected ~{target} mm/s, got {result:.6f}")

    def test_dc_offset_does_not_inflate_ac_rms(self):
        """Adding a DC offset must not change the AC RMS."""
        target = 5.0  # mm/s RMS
        sig_no_dc = _sine_m_s(target)
        # Add a large DC offset in m/s (50 mm/s equivalent)
        sig_with_dc = sig_no_dc + 0.05

        rms_no_dc = velocity_rms_mm_s(sig_no_dc, unit="m/s")
        rms_with_dc = velocity_rms_mm_s(sig_with_dc, unit="m/s")
        self.assertAlmostEqual(rms_no_dc, rms_with_dc, delta=target * 0.001,
                               msg="DC offset must not change the AC RMS")

    def test_mm_s_unit_path(self):
        """Passing unit='mm/s' with a signal already in mm/s must not scale."""
        # Construct a sine directly in mm/s
        target = 10.0  # mm/s RMS
        amplitude = target * math.sqrt(2.0)
        t = np.linspace(0.0, 1.0, 4096, endpoint=False)
        sig_mm_s = amplitude * np.sin(2.0 * math.pi * 50.0 * t)

        result = velocity_rms_mm_s(sig_mm_s, unit="mm/s")
        self.assertAlmostEqual(result, target, delta=target * 0.001,
                               msg=f"unit='mm/s' path: expected ~{target}, got {result:.6f}")

    def test_m_s_and_mm_s_paths_agree(self):
        """unit='m/s' and unit='mm/s' must return the same result when the
        signal is in the correct units for each."""
        target = 8.0  # mm/s RMS
        sig_m_s = _sine_m_s(target)
        sig_mm_s = sig_m_s * 1000.0  # same physical signal, different units

        r_m_s = velocity_rms_mm_s(sig_m_s, unit="m/s")
        r_mm_s = velocity_rms_mm_s(sig_mm_s, unit="mm/s")
        self.assertAlmostEqual(r_m_s, r_mm_s, delta=target * 0.001)

    def test_empty_signal_raises(self):
        """Empty signal must raise ValueError."""
        with self.assertRaises(ValueError):
            velocity_rms_mm_s(np.array([]), unit="m/s")

    def test_unknown_unit_raises(self):
        """Unknown unit string must raise ValueError."""
        sig = _sine_m_s(5.0)
        with self.assertRaises(ValueError):
            velocity_rms_mm_s(sig, unit="cm/s")

    def test_2d_signal_raises(self):
        """2-D input must raise ValueError."""
        sig = np.zeros((4, 100))
        with self.assertRaises(ValueError):
            velocity_rms_mm_s(sig, unit="m/s")


class TestIsoZone(unittest.TestCase):
    """Tests for iso_zone() using fixed boundaries (deterministic, no config I/O)."""

    def _zone(self, v: float) -> str:
        return iso_zone(v, boundaries=_FIXED_BOUNDARIES)["zone"]

    # --- Zone A (v <= 2.8) ---
    def test_zone_a_below_ab(self):
        self.assertEqual(self._zone(2.79), "A")

    def test_zone_a_at_ab_boundary(self):
        """Exactly at the A/B boundary still -> A (<=)."""
        self.assertEqual(self._zone(2.8), "A")

    # --- Zone B (2.8 < v <= 7.1) ---
    def test_zone_b_just_above_ab(self):
        self.assertEqual(self._zone(2.81), "B")

    def test_zone_b_mid(self):
        self.assertEqual(self._zone(5.0), "B")

    def test_zone_b_at_bc_boundary(self):
        self.assertEqual(self._zone(7.1), "B")

    # --- Zone C (7.1 < v <= 18.0) ---
    def test_zone_c_just_above_bc(self):
        self.assertEqual(self._zone(7.11), "C")

    def test_zone_c_mid(self):
        self.assertEqual(self._zone(12.0), "C")

    def test_zone_c_at_cd_boundary(self):
        self.assertEqual(self._zone(18.0), "C")

    # --- Zone D (v > 18.0) ---
    def test_zone_d_just_above_cd(self):
        self.assertEqual(self._zone(18.01), "D")

    def test_zone_d_high(self):
        self.assertEqual(self._zone(50.0), "D")

    # --- Return structure ---
    def test_return_keys(self):
        """iso_zone must return all required keys."""
        result = iso_zone(5.0, boundaries=_FIXED_BOUNDARIES)
        self.assertIn("v_rms_mm_s", result)
        self.assertIn("zone", result)
        self.assertIn("description", result)

    def test_return_v_rms_passthrough(self):
        """v_rms_mm_s in the result must equal the input value."""
        v = 12.345
        result = iso_zone(v, boundaries=_FIXED_BOUNDARIES)
        self.assertAlmostEqual(result["v_rms_mm_s"], v, places=10)

    def test_description_is_non_empty_ascii(self):
        """Descriptions must be non-empty and ASCII-safe."""
        for v in (1.0, 5.0, 12.0, 25.0):
            result = iso_zone(v, boundaries=_FIXED_BOUNDARIES)
            desc = result["description"]
            self.assertTrue(len(desc) > 0, "description must not be empty")
            desc.encode("ascii")  # raises if non-ASCII chars present

    def test_zone_a_description_content(self):
        result = iso_zone(1.0, boundaries=_FIXED_BOUNDARIES)
        self.assertIn("Good", result["description"])

    def test_zone_d_description_content(self):
        result = iso_zone(25.0, boundaries=_FIXED_BOUNDARIES)
        self.assertIn("Unacceptable", result["description"])

    # --- Boundary-override parameter ---
    def test_custom_boundaries(self):
        """A custom boundary dict must override the config values."""
        custom = {"A_B": 1.0, "B_C": 5.0, "C_D": 10.0}
        self.assertEqual(iso_zone(0.5,  boundaries=custom)["zone"], "A")
        self.assertEqual(iso_zone(3.0,  boundaries=custom)["zone"], "B")
        self.assertEqual(iso_zone(7.0,  boundaries=custom)["zone"], "C")
        self.assertEqual(iso_zone(15.0, boundaries=custom)["zone"], "D")


class TestAssessIso(unittest.TestCase):
    """End-to-end tests for assess_iso()."""

    def _assess(self, target_rms_mm_s: float, unit: str = "m/s") -> dict:
        if unit == "m/s":
            sig = _sine_m_s(target_rms_mm_s)
        else:  # mm/s
            amplitude = target_rms_mm_s * math.sqrt(2.0)
            t = np.linspace(0.0, 1.0, 4096, endpoint=False)
            sig = amplitude * np.sin(2.0 * math.pi * 50.0 * t)
        return assess_iso(sig, unit=unit)

    def test_zone_a_end_to_end(self):
        """Signal with RMS ~1.4 mm/s must land in zone A."""
        result = self._assess(1.4)
        self.assertEqual(result["zone"], "A")
        self.assertAlmostEqual(result["v_rms_mm_s"], 1.4, delta=1.4 * 0.01)

    def test_zone_b_end_to_end(self):
        """Signal with RMS ~5.0 mm/s must land in zone B."""
        result = self._assess(5.0)
        self.assertEqual(result["zone"], "B")
        self.assertAlmostEqual(result["v_rms_mm_s"], 5.0, delta=5.0 * 0.01)

    def test_zone_c_end_to_end(self):
        """Signal with RMS ~12.0 mm/s must land in zone C."""
        result = self._assess(12.0)
        self.assertEqual(result["zone"], "C")

    def test_zone_d_end_to_end(self):
        """Signal with RMS ~25.0 mm/s must land in zone D."""
        result = self._assess(25.0)
        self.assertEqual(result["zone"], "D")

    def test_mm_s_unit_assess(self):
        """assess_iso must work when unit='mm/s'."""
        result = self._assess(5.0, unit="mm/s")
        self.assertEqual(result["zone"], "B")

    def test_return_structure(self):
        """assess_iso must return the same dict structure as iso_zone."""
        result = self._assess(5.0)
        self.assertIn("v_rms_mm_s", result)
        self.assertIn("zone", result)
        self.assertIn("description", result)

    def test_descriptions_ascii_only(self):
        """All zone descriptions returned by assess_iso must be ASCII-safe."""
        for target in (1.4, 5.0, 12.0, 25.0):
            result = self._assess(target)
            result["description"].encode("ascii")  # raises UnicodeEncodeError if not ASCII


class TestBandLimiting(unittest.TestCase):
    """ISO 20816 band-limited RMS (fs + band given) vs broadband."""

    def test_bandlimit_attenuates_out_of_band(self):
        fs = 25600.0
        t = np.arange(int(fs)) / fs
        # 50 Hz in-band tone + strong 5 kHz out-of-band tone (both 0.005 m/s amp)
        v = 0.005 * np.sin(2 * np.pi * 50 * t) + 0.005 * np.sin(2 * np.pi * 5000 * t)
        broadband = velocity_rms_mm_s(v, unit="m/s")
        band = velocity_rms_mm_s(v, unit="m/s", fs=fs, band_hz=[10.0, 1000.0])
        self.assertLess(band, broadband * 0.85)          # 5 kHz removed
        self.assertAlmostEqual(band, 0.005 / math.sqrt(2) * 1000, delta=0.3)  # 50 Hz survives

    def test_assess_iso_reports_method(self):
        fs = 25600.0
        t = np.arange(int(fs)) / fs
        v = 0.003 * np.sin(2 * np.pi * 50 * t)
        bb = assess_iso(v, unit="m/s")
        bl = assess_iso(v, unit="m/s", fs=fs)
        self.assertEqual(bb["method"], "broadband")
        self.assertEqual(bl["method"], "band-limited")
        self.assertEqual(bl["band_hz"], [10.0, 1000.0])


if __name__ == "__main__":
    unittest.main()
