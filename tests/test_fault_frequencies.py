"""
Unit tests for physics/fault_frequencies.py - the single source of truth.
Includes the Project Guide's sanity relationships. Run from repo root:
    python -m unittest tests.test_fault_frequencies
"""
from __future__ import annotations

import unittest

from config import load_config
from physics.fault_frequencies import (BearingGeometry, bdf, bpfi, bpfo, bsf,
                                       fault_lines, fr_from_rpm, ftf,
                                       fundamental_frequencies)


class TestFaultFrequencies(unittest.TestCase):
    def setUp(self):
        self.geom = BearingGeometry.from_config()
        self.fr = fr_from_rpm(load_config()["shaft"]["rpm"])

    def test_sanity_sum(self):
        # BPFO + BPFI == n * fr
        self.assertAlmostEqual(
            bpfo(self.fr, self.geom) + bpfi(self.fr, self.geom),
            self.geom.Nb * self.fr, places=6)

    def test_sanity_ftf(self):
        # FTF == BPFO / n
        self.assertAlmostEqual(
            ftf(self.fr, self.geom),
            bpfo(self.fr, self.geom) / self.geom.Nb, places=6)

    def test_bdf_is_twice_bsf(self):
        self.assertAlmostEqual(
            bdf(self.fr, self.geom), 2.0 * bsf(self.fr, self.geom), places=6)

    def test_bpfi_gt_bpfo(self):
        self.assertGreater(bpfi(self.fr, self.geom), bpfo(self.fr, self.geom))

    def test_fundamentals_keys(self):
        f = fundamental_frequencies(self.fr, self.geom)
        self.assertEqual(set(f), {"shaft", "FTF", "BPFO", "BPFI", "BSF", "BDF"})
        self.assertAlmostEqual(f["shaft"], self.fr)

    def test_known_values(self):
        # Nb=8, Bd=8, Pd=38, theta=0 -> gamma=8/38; check a couple of numbers.
        g = BearingGeometry(Nb=8, Bd=8.0, Pd=38.0, theta_deg=0.0)
        fr = 30.0
        self.assertAlmostEqual(g.gamma, 8.0 / 38.0, places=6)
        # BPFO = 4*30*(1-8/38) = 120*0.789473.. = 94.7368
        self.assertAlmostEqual(bpfo(fr, g), 4 * 30 * (1 - 8 / 38), places=4)

    def test_fault_lines_nonempty_and_positive(self):
        lines = fault_lines(self.fr, self.geom)
        self.assertGreater(len(lines), 0)
        self.assertTrue(all(l.hz > 0 for l in lines))
        fams = {l.family for l in lines}
        self.assertTrue({"shaft", "BPFO", "BPFI", "FTF", "BSF", "BDF"} <= fams)

    def test_scales_with_fr(self):
        a = fundamental_frequencies(10.0, self.geom)
        b = fundamental_frequencies(20.0, self.geom)
        for k in a:
            self.assertAlmostEqual(b[k], 2 * a[k], places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
