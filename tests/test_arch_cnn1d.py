"""
Unit tests for model/architectures/cnn1d.py - the 1-D CNN candidate encoder.
Run from repo root:
    python -m unittest tests.test_arch_cnn1d

ASCII-only console output.
"""
from __future__ import annotations

import unittest

import torch

from model.architectures.base import build_model
import model.architectures.cnn1d  # noqa: F401  (registers "cnn1d")


class TestCNN1DArchitecture(unittest.TestCase):
    NUM_CLASSES = 4
    BATCH = 4

    def _build_and_check(self, window_size: int):
        model = build_model("cnn1d", window_size=window_size, num_classes=self.NUM_CLASSES)
        x = torch.randn(self.BATCH, 1, window_size)
        out = model(x)

        # 3 heads present with the contracted shapes.
        self.assertIn("class_logits", out)
        self.assertIn("health", out)
        self.assertIn("anomaly", out)
        self.assertEqual(tuple(out["class_logits"].shape), (self.BATCH, self.NUM_CLASSES))
        self.assertEqual(tuple(out["health"].shape), (self.BATCH,))
        self.assertEqual(tuple(out["anomaly"].shape), (self.BATCH,))
        return model, out

    def test_forward_shapes_small_window(self):
        self._build_and_check(window_size=2048)

    def test_forward_shapes_large_window(self):
        self._build_and_check(window_size=16384)

    def test_embed_dim_and_param_count(self):
        model, _ = self._build_and_check(window_size=4096)
        encoder = model.encoder

        # embed_dim attribute is set on the encoder.
        self.assertTrue(hasattr(encoder, "embed_dim"))
        self.assertIsInstance(encoder.embed_dim, int)
        self.assertGreater(encoder.embed_dim, 0)

        # Param count is finite (no NaN/inf) and strictly positive.
        n_params = sum(p.numel() for p in model.parameters())
        self.assertIsInstance(n_params, int)
        self.assertGreater(n_params, 0)
        for p in model.parameters():
            self.assertTrue(torch.isfinite(p).all())

    def test_gradient_flow(self):
        model, out = self._build_and_check(window_size=2048)

        labels = torch.randint(0, self.NUM_CLASSES, (self.BATCH,))
        loss = (
            torch.nn.functional.cross_entropy(out["class_logits"], labels)
            + out["health"].mean()
            + out["anomaly"].mean()
        )
        loss.backward()

        grads = [p.grad for p in model.parameters() if p.grad is not None]
        self.assertGreater(len(grads), 0, "expected at least one parameter to receive a gradient")
        self.assertTrue(any(torch.any(g != 0) for g in grads),
                        "expected at least one non-zero gradient (gradient flow)")


if __name__ == "__main__":
    unittest.main()
