"""
test_arch_tcn.py - unit tests for the TCN encoder candidate (model/architectures/tcn.py).

Covers: forward shapes at multiple window sizes, parameter sanity, embed_dim,
gradient flow through the full PrismModel + multitask loss, and robustness to
an odd-ish input length.

ASCII-only console output.
"""
from __future__ import annotations

import unittest

import torch

from model.architectures.base import build_model
from model.heads import multitask_loss

NUM_CLASSES = 4


def _build(window_size: int):
    return build_model("tcn", window_size=window_size, num_classes=NUM_CLASSES)


class TestTCNArchitecture(unittest.TestCase):

    def _check_forward_shapes(self, window_size: int):
        model = _build(window_size)
        x = torch.randn(4, 1, window_size)
        out = model(x)

        self.assertIn("class_logits", out)
        self.assertIn("health", out)
        self.assertIn("anomaly", out)

        self.assertEqual(tuple(out["class_logits"].shape), (4, NUM_CLASSES))
        self.assertEqual(tuple(out["health"].shape), (4,))
        self.assertEqual(tuple(out["anomaly"].shape), (4,))

        self.assertTrue(torch.isfinite(out["class_logits"]).all())
        self.assertTrue(torch.isfinite(out["health"]).all())
        self.assertTrue(torch.isfinite(out["anomaly"]).all())

        return model, out

    def test_forward_shapes_L2048(self):
        self._check_forward_shapes(2048)

    def test_forward_shapes_L16384(self):
        self._check_forward_shapes(16384)

    def test_param_count_and_embed_dim(self):
        model = _build(4096)
        n_params = sum(p.numel() for p in model.parameters())
        self.assertGreater(n_params, 0)
        self.assertTrue(torch.isfinite(torch.tensor(float(n_params))))
        self.assertLess(n_params, 1_000_000)

        self.assertTrue(hasattr(model.encoder, "embed_dim"))
        self.assertIsInstance(model.encoder.embed_dim, int)
        self.assertGreater(model.encoder.embed_dim, 0)

    def test_gradient_flow(self):
        model = _build(2048)
        x = torch.randn(4, 1, 2048)
        labels = torch.randint(0, NUM_CLASSES, (4,))

        out = model(x)
        loss, components = multitask_loss(out, labels, normal_index=0)

        self.assertTrue(torch.isfinite(loss))
        loss.backward()

        # At least one parameter must have received a non-zero, finite gradient.
        saw_grad = False
        for name, p in model.named_parameters():
            if p.grad is not None:
                self.assertTrue(torch.isfinite(p.grad).all(),
                                f"non-finite grad in {name}")
                if torch.any(p.grad != 0):
                    saw_grad = True
        self.assertTrue(saw_grad, "no parameter received a non-zero gradient")

        # Embedding-producing parameters specifically must be receiving grads.
        enc_params = list(model.encoder.parameters())
        self.assertTrue(any(p.grad is not None and torch.any(p.grad != 0)
                            for p in enc_params),
                        "encoder received no gradient")

    def test_odd_length_does_not_crash(self):
        # L=3000 is not a power of two and not evenly divisible by the stem's
        # stride/pool factors - exercise the "same"-padding + length-matching
        # logic in _ResidualBlock under an awkward length.
        L = 3000
        model = _build(L)
        x = torch.randn(3, 1, L)
        out = model(x)

        self.assertEqual(tuple(out["class_logits"].shape), (3, NUM_CLASSES))
        self.assertEqual(tuple(out["health"].shape), (3,))
        self.assertEqual(tuple(out["anomaly"].shape), (3,))
        self.assertTrue(torch.isfinite(out["class_logits"]).all())


if __name__ == "__main__":
    unittest.main()
