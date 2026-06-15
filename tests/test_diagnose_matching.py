"""Unit tests for shaft-comb precedence in physics.diagnose.match_peaks.

SKF 6203 fault orders all sit within the match tolerance of an integer shaft
harmonic (BSF 1.994x, BPFO 3.053x, BDF 3.988x, BPFI 4.947x). BSF/BDF sit only
~0.31% from 2X/4X. A misalignment / looseness comb (peaks at exact 2X/3X/4X/5X)
must be claimed by the shaft, not the bearing; a genuinely non-integer peak on the
bearing order must still match.
Numbers below mirror the real 1500 rpm zht1_2026 observations (2026-06-13):
healthy comb peak 75.15 Hz (3.005x) rejected, defective BPFO 77.12 Hz (3.083x) kept.
"""
import unittest

from physics.diagnose import match_peaks, _confirm_families
from physics.fault_frequencies import FaultLine

FR = 25.013          # measured 1X (1500 rpm)
BPFO = 76.326        # 3.0530 x 25.0 (SKF 6203 theory anchored on nominal fr)
TOL = 2.0

BPFO_X1 = FaultLine(family="BPFO", label="BPFO x1", hz=BPFO, order=1, kind="harmonic")


class TestShaftCombPrecedence(unittest.TestCase):
    def test_integer_comb_peak_rejected(self):
        # 75.15 Hz = 3.005 x fr: inside BPFO tolerance, but closer to 3X -> shaft claims it
        peaks = [{"hz": 75.15, "amp": 1.0}]
        self.assertEqual(
            match_peaks(peaks, [BPFO_X1], TOL, comb_fr_hz=FR), [])

    def test_true_bpfo_peak_kept(self):
        # 77.12 Hz = 3.083 x fr: closer to BPFO theory than to 3X -> bearing match
        peaks = [{"hz": 77.12, "amp": 1.0}]
        m = match_peaks(peaks, [BPFO_X1], TOL, comb_fr_hz=FR)
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["family"], "BPFO")

    def test_doublet_picks_the_noninteger_peak(self):
        # both the 3X line and the true BPFO peak present (the defective-file doublet);
        # even with the comb peak stronger, only the non-integer peak may match
        peaks = [{"hz": 74.93, "amp": 5.0}, {"hz": 77.12, "amp": 1.0}]
        m = match_peaks(peaks, [BPFO_X1], TOL, comb_fr_hz=FR)
        self.assertEqual(len(m), 1)
        self.assertAlmostEqual(m[0]["peak_hz"], 77.12)

    def test_precedence_off_keeps_legacy_behavior(self):
        # comb_fr_hz=None -> the pre-fix behavior (comb peak matches)
        peaks = [{"hz": 75.15, "amp": 1.0}]
        m = match_peaks(peaks, [BPFO_X1], TOL, comb_fr_hz=None)
        self.assertEqual(len(m), 1)

    def test_subsynchronous_lines_unaffected(self):
        # FTF 0.381x rounds to n=0 -> precedence never fires below ~0.5x
        ftf = FaultLine(family="FTF", label="FTF x1", hz=9.54, order=1, kind="harmonic")
        peaks = [{"hz": 9.55, "amp": 1.0}]
        m = match_peaks(peaks, [ftf], TOL, comb_fr_hz=FR)
        self.assertEqual(len(m), 1)


def _harm(fam, order, hz, amp):
    return {"family": fam, "label": f"{fam} x{order}", "kind": "harmonic",
            "order": order, "theoretical_hz": hz, "peak_hz": hz,
            "deviation_pct": 0.0, "amp": amp}


class TestModulationDepthGate(unittest.TestCase):
    """Numbers mirror the 2026-06-13 probes: genuine combs 20-54% of the mean
    envelope level, noise-ripple false positives 8.5-9.1%, threshold 15%."""

    def test_deep_comb_confirmed(self):
        fams = _confirm_families(
            [_harm("BPFO", 1, 76.2, 3.7e-5), _harm("BPFO", 2, 152.4, 2.0e-5)],
            env_mean=6.9e-5, min_depth_pct=15.0)
        self.assertTrue(fams["BPFO"]["confirmed"])
        self.assertGreater(fams["BPFO"]["mod_depth_pct"], 50.0)

    def test_shallow_ripple_rejected(self):
        # harmonic series present, but peak is ~9% of the envelope mean
        fams = _confirm_families(
            [_harm("BSF", 1, 29.7, 2.5e-6), _harm("BSF", 2, 59.4, 2.2e-6)],
            env_mean=2.7e-5, min_depth_pct=15.0)
        self.assertFalse(fams["BSF"]["confirmed"])

    def test_no_gate_without_env_mean(self):
        # legacy path: no env_mean -> depth not computed, harmonics rule alone
        fams = _confirm_families(
            [_harm("BSF", 1, 29.7, 2.5e-6), _harm("BSF", 2, 59.4, 2.2e-6)])
        self.assertTrue(fams["BSF"]["confirmed"])
        self.assertNotIn("mod_depth_pct", fams["BSF"])


if __name__ == "__main__":
    unittest.main()
