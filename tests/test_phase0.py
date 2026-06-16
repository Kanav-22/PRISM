"""
Phase 0 unit tests - no lab data required (pure logic + in-memory storage).
Run from repo root:  python -m pytest tests/test_phase0.py  (or python -m unittest)
"""
from __future__ import annotations

import unittest

import numpy as np

from config import load_config
from ingestion.resample import compute_ratio, resample_signal
from ingestion.windowing import (make_windows, normalize_windows,
                                 revolutions_spanned, window_size_for_revolutions)
from storage.store import SQLiteStore


class TestConfig(unittest.TestCase):
    def test_loads_and_has_required_blocks(self):
        cfg = load_config()
        for key in ("source", "resample", "bearing", "classes", "windowing",
                    "routing", "storage", "paths"):
            self.assertIn(key, cfg)

    def test_defaults_per_spec(self):
        cfg = load_config()
        self.assertEqual(cfg["source"]["source_fs"], 51200)
        self.assertEqual(cfg["resample"]["model_fs"], 51200)
        # geometry CONFIRMED 2026-06-14 (SKF 6203, confirmed part number)
        self.assertFalse(cfg["bearing"]["estimated"])
        self.assertEqual(cfg["bearing"]["Nb"], 8)
        self.assertAlmostEqual(cfg["bearing"]["Bd"], 6.747)
        self.assertAlmostEqual(cfg["bearing"]["Pd"], 28.5)
        self.assertEqual(cfg["classes"]["num_classes"], 4)


class TestResample(unittest.TestCase):
    def test_exact_ratios(self):
        self.assertEqual(compute_ratio(48000, 51200), (16, 15))
        self.assertEqual(compute_ratio(25600, 51200), (2, 1))
        self.assertEqual(compute_ratio(12000, 51200), (64, 15))

    def test_identity_passthrough(self):
        x = np.random.randn(1000).astype(np.float32)
        y = resample_signal(x, 51200, 51200, verbose=False)
        self.assertEqual(len(y), len(x))

    def test_length_scales_with_ratio(self):
        x = np.random.randn(25600).astype(np.float32)
        y = resample_signal(x, 25600, 51200, verbose=False)
        self.assertAlmostEqual(len(y), 51200, delta=4)


class TestWindowing(unittest.TestCase):
    def test_shapes_and_stride(self):
        x = np.arange(10000, dtype=np.float32)
        w = make_windows(x, window_size=1000, stride=500,
                         normalize="none", verbose=False)
        self.assertEqual(w.shape, (19, 1000))

    def test_per_window_normalize(self):
        x = np.random.randn(5000).astype(np.float32) * 7 + 3
        w = make_windows(x, window_size=1000, stride=1000,
                         normalize="per_window", verbose=False)
        self.assertTrue(np.allclose(w.mean(axis=1), 0, atol=1e-5))
        self.assertTrue(np.allclose(w.std(axis=1), 1, atol=1e-4))

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            make_windows(np.zeros(10), window_size=1000, verbose=False)

    def test_revolutions_helpers(self):
        # 51200 Hz, 2000 rpm -> 1 rev = 1536 samples
        self.assertEqual(window_size_for_revolutions(51200, 2000, 1), 1536)
        self.assertAlmostEqual(revolutions_spanned(1536, 51200, 2000), 1.0, places=3)

    def test_flat_window_no_nan(self):
        w = normalize_windows(np.ones((3, 100), dtype=np.float32), "per_window")
        self.assertFalse(np.isnan(w).any())


class TestStore(unittest.TestCase):
    def test_roundtrip(self):
        s = SQLiteStore(":memory:")
        sid = s.add_session(name="t", rpm=2002)
        rid = s.add_recording(oros_file="f.txt", health_state="normal",
                              session_id=sid, bearing_geometry={"Nb": 8})
        did = s.add_diagnosis(recording_id=rid, source="physics", verdict="healthy",
                              health_index=95.0, matched_peaks=[{"name": "1X"}])
        rec = s.get_recording(rid)
        self.assertEqual(rec["health_state"], "normal")
        self.assertEqual(rec["bearing_geometry"], {"Nb": 8})  # JSON round-trips
        self.assertEqual(s.latest_diagnosis(rid)["id"], did)
        self.assertEqual(len(s.list_recordings(health_state="normal")), 1)
        s.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
