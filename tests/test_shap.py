"""
Unit tests for xai/shap_analysis.py - SHAP frequency-band attribution.
Run from repo root:
    python -m unittest tests.test_shap

FAST and deterministic: a tiny "mlp" model and a synthetic sine window. No big
checkpoints, no CWRU files.

ASCII-only console output.
"""
from __future__ import annotations

import unittest

import numpy as np
import torch

from model.architectures.base import build_model
from xai.shap_analysis import explain_shap, frequency_shap, top_shap_frequencies


class TestShapAnalysis(unittest.TestCase):
    WINDOW_SIZE = 512
    NUM_CLASSES = 4
    FS = 4096.0
    N_BANDS = 8
    NSAMPLES = 50

    # minimal cfg stub: only what frequency_shap/explain_shap touch.
    CFG = {"xai": {"occlusion_fmax_hz": 2000.0}}

    @classmethod
    def setUpClass(cls):
        torch.manual_seed(0)
        np.random.seed(0)
        cls.model = build_model("mlp", window_size=cls.WINDOW_SIZE,
                                num_classes=cls.NUM_CLASSES, cfg=None)
        cls.model.eval()
        cls.device = "cpu"

        t = np.arange(cls.WINDOW_SIZE, dtype=np.float64) / cls.FS
        # synthetic window: a clean sine plus a touch of noise (deterministic seed)
        cls.x = (np.sin(2 * np.pi * 300.0 * t)
                 + 0.1 * np.random.RandomState(0).randn(cls.WINDOW_SIZE)).astype(np.float32)

    def test_frequency_shap_shapes_and_values(self):
        centers, sv = frequency_shap(
            self.model, self.x, fs=self.FS, n_bands=self.N_BANDS,
            nsamples=self.NSAMPLES, device=self.device, cfg=self.CFG)

        centers = np.asarray(centers)
        sv = np.asarray(sv)

        self.assertEqual(centers.shape, (self.N_BANDS,))
        self.assertEqual(sv.shape, (self.N_BANDS,))

        # band centers strictly increasing
        self.assertTrue(np.all(np.diff(centers) > 0))

        # shap values are finite numbers
        self.assertTrue(np.all(np.isfinite(sv)))

    def test_top_shap_frequencies_sorted_and_bounded(self):
        centers = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        shap_values = np.array([0.05, -0.2, 0.4, 0.0, 0.1])

        top = top_shap_frequencies(centers, shap_values, k=6)

        # only positive entries are returned
        self.assertTrue(all(v > 0 for _, v in top))
        # at most k (here, fewer than k positive values exist: 0.4, 0.1, 0.05)
        self.assertLessEqual(len(top), 6)
        self.assertEqual(len(top), 3)

        # sorted descending by shap value
        values = [v for _, v in top]
        self.assertEqual(values, sorted(values, reverse=True))

        # the largest positive value (0.4 @ 30 Hz) comes first
        self.assertEqual(top[0], (30.0, 0.4))

    def test_top_shap_frequencies_respects_k(self):
        centers = np.arange(10, dtype=float)
        shap_values = np.linspace(1.0, 0.1, 10)  # all positive, descending

        top = top_shap_frequencies(centers, shap_values, k=3)
        self.assertEqual(len(top), 3)
        values = [v for _, v in top]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_explain_shap_returns_documented_keys(self):
        rep = explain_shap(
            self.model, self.x, fs=self.FS, n_bands=self.N_BANDS,
            nsamples=self.NSAMPLES, device=self.device, cfg=self.CFG)

        for key in ("class_idx", "centers", "shap_values", "top_frequencies", "base_value"):
            self.assertIn(key, rep)

        self.assertIsInstance(rep["class_idx"], int)
        self.assertEqual(np.asarray(rep["centers"]).shape, (self.N_BANDS,))
        self.assertEqual(np.asarray(rep["shap_values"]).shape, (self.N_BANDS,))
        self.assertTrue(np.all(np.isfinite(np.asarray(rep["shap_values"]))))
        self.assertIsInstance(rep["top_frequencies"], list)
        self.assertLessEqual(len(rep["top_frequencies"]), 6)
        self.assertIsInstance(rep["base_value"], float)
        self.assertTrue(np.isfinite(rep["base_value"]))


if __name__ == "__main__":
    unittest.main()
