"""
tests/test_xai.py - fast structural tests for attribution + physics_agreement
(no big models / no CWRU). Run: python -m unittest tests.test_xai
"""
from __future__ import annotations

import unittest

import numpy as np

from config import load_config
from model.architectures.base import build_model
from physics.fault_frequencies import BearingGeometry
from xai.attribution import frequency_importance, top_frequencies
from xai.physics_agreement import check_agreement


class TestAttribution(unittest.TestCase):
    def test_frequency_importance_shapes(self):
        cfg = load_config()
        m = build_model("mlp", window_size=512, num_classes=4, cfg=cfg)
        x = np.sin(2 * np.pi * 1000 * np.arange(512) / 51200.0).astype(np.float32)
        centers, imp, cidx, probs = frequency_importance(
            m, x, fs=51200.0, n_bands=16, fmax=12000, device="cpu")
        self.assertEqual(len(centers), 16)
        self.assertEqual(len(imp), 16)
        self.assertTrue(np.all(np.diff(centers) > 0))
        self.assertEqual(len(probs), 4)
        self.assertTrue(0 <= cidx < 4)

    def test_top_frequencies(self):
        centers = np.array([10.0, 20.0, 30.0])
        imp = np.array([0.0, 0.5, 0.1])
        top = top_frequencies(centers, imp, k=2)
        self.assertEqual(top[0][0], 20.0)


class TestPhysicsAgreement(unittest.TestCase):
    def test_check_agreement_structure(self):
        cfg = load_config()
        m = build_model("mlp", window_size=512, num_classes=4, cfg=cfg)
        b = cfg["cwru"]["bearing"]
        geom = BearingGeometry(Nb=b["Nb"], Bd=b["Bd"], Pd=b["Pd"], theta_deg=b["theta_deg"])
        sig = np.random.default_rng(0).standard_normal(4096).astype(np.float32)
        rep = check_agreement(m, sig, 51200.0, window_size=512, geom=geom,
                              fr_hz=30.0, cfg=cfg, device="cpu")
        for key in ("predicted", "confidence", "physics_family", "physics_energy",
                    "agree", "model_top_freqs", "overlay"):
            self.assertIn(key, rep)
        self.assertIn(rep["predicted"], cfg["classes"]["names"])
        self.assertIsInstance(rep["agree"], bool)
        self.assertEqual(set(rep["physics_energy"]),
                         {"outer_race", "inner_race", "ball_fault"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
