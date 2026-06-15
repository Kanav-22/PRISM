"""
test_counterfactual.py - fast, deterministic checks of xai.counterfactual.

Uses the trivial 'mlp' architecture with a small synthetic window so the test
runs quickly without loading any pretrained checkpoint or CWRU data.

ASCII-only console output.
"""
from __future__ import annotations

import unittest

import numpy as np
import torch

from config import load_config
from model.architectures.base import build_model
from xai.attribution import normalize_window, predict_probs
from xai.counterfactual import counterfactual

WINDOW_SIZE = 512
NUM_CLASSES = 4
FS = 51200.0


def _synthetic_window(seed=0, freq_hz=1500.0, n=WINDOW_SIZE, fs=FS):
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / fs
    sig = np.sin(2.0 * np.pi * freq_hz * t) + 0.05 * rng.standard_normal(n)
    return sig.astype(np.float32)


class TestCounterfactual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.manual_seed(0)
        cls.cfg = load_config()
        cls.device = "cpu"
        cls.model = build_model("mlp", window_size=WINDOW_SIZE,
                                num_classes=NUM_CLASSES, cfg=cls.cfg)
        cls.model.eval()
        cls.x = _synthetic_window()
        cls.target_index = int(cls.cfg["classes"]["names"].index("normal"))

    def _run(self, **kwargs):
        kwargs.setdefault("steps", 50)
        return counterfactual(self.model, self.x, fs=FS, cfg=self.cfg,
                              device=self.device, **kwargs)

    def test_returns_documented_keys_with_correct_types_and_shapes(self):
        rep = self._run()

        expected_keys = {
            "original_class", "original_probs", "target_index", "success",
            "steps_used", "final_target_prob", "delta", "rel_l2_change",
            "change_spectrum", "top_changed_freqs",
        }
        self.assertEqual(expected_keys, set(rep.keys()))

        self.assertIsInstance(rep["original_class"], int)
        self.assertIsInstance(rep["target_index"], int)
        self.assertIsInstance(rep["success"], bool)
        self.assertIsInstance(rep["steps_used"], int)
        self.assertIsInstance(rep["final_target_prob"], float)
        self.assertIsInstance(rep["rel_l2_change"], float)

        self.assertIsInstance(rep["original_probs"], list)
        self.assertEqual(len(rep["original_probs"]), NUM_CLASSES)
        for p in rep["original_probs"]:
            self.assertIsInstance(p, float)

        # delta: additive change in normalized units, same length as the window
        delta = rep["delta"]
        self.assertIsInstance(delta, np.ndarray)
        self.assertEqual(delta.shape, (WINDOW_SIZE,))

        # change_spectrum: (centers_hz, magnitude), centers strictly increasing
        centers, magnitude = rep["change_spectrum"]
        centers = np.asarray(centers)
        magnitude = np.asarray(magnitude)
        self.assertEqual(centers.shape, magnitude.shape)
        self.assertTrue(np.all(np.diff(centers) > 0),
                        "band centers must be strictly increasing")

        # top_changed_freqs: list of (hz, magnitude) tuples
        self.assertIsInstance(rep["top_changed_freqs"], list)
        for item in rep["top_changed_freqs"]:
            self.assertIsInstance(item, tuple)
            self.assertEqual(len(item), 2)
            hz, mag = item
            self.assertIsInstance(hz, float)
            self.assertIsInstance(mag, float)

    def test_rel_l2_change_nonnegative_and_finite_steps_used_bounded(self):
        steps = 50
        rep = self._run(steps=steps)

        self.assertGreaterEqual(rep["rel_l2_change"], 0.0)
        self.assertTrue(np.isfinite(rep["rel_l2_change"]))
        self.assertLessEqual(rep["steps_used"], steps)
        self.assertGreater(rep["steps_used"], 0)

    def test_optimization_does_not_decrease_target_probability(self):
        rep = self._run(steps=50)

        xn = normalize_window(self.x)
        original_target_prob = float(predict_probs(self.model, xn, self.device)[rep["target_index"]])

        small_eps = 1e-6
        self.assertGreaterEqual(rep["final_target_prob"],
                                original_target_prob - small_eps)


if __name__ == "__main__":
    unittest.main()
