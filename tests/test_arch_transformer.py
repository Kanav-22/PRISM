"""
test_arch_transformer.py - contract tests for the "transformer" candidate encoder.

Verifies (per BaseEncoder contract, model/architectures/base.py):
  - build_model("transformer", ...) returns class_logits [B, num_classes],
    health [B], anomaly [B] for both a short window (2048) and the full
    configured window (16384).
  - the internal token sequence length stays bounded (<= 256) at L=16384,
    i.e. the strided-conv stem caps attention cost regardless of window size.
  - parameter count is finite and > 0; embed_dim is set.
  - gradients flow end-to-end (loss.backward() populates .grad).

ASCII-only console output.
"""
from __future__ import annotations

import unittest

import torch

from model.architectures.base import build_model
from model.architectures.transformer import TARGET_TOKENS

NUM_CLASSES = 4
BATCH = 4


class TestTransformerArchitecture(unittest.TestCase):

    def _build_and_check(self, window_size: int):
        torch.manual_seed(0)
        model = build_model("transformer", window_size=window_size, num_classes=NUM_CLASSES)
        x = torch.randn(BATCH, 1, window_size)
        out = model(x)

        self.assertIn("class_logits", out)
        self.assertIn("health", out)
        self.assertIn("anomaly", out)
        self.assertEqual(tuple(out["class_logits"].shape), (BATCH, NUM_CLASSES))
        self.assertEqual(tuple(out["health"].shape), (BATCH,))
        self.assertEqual(tuple(out["anomaly"].shape), (BATCH,))
        return model, out

    def test_forward_short_window(self):
        self._build_and_check(2048)

    def test_forward_long_window(self):
        self._build_and_check(16384)

    def test_token_count_bounded_at_long_window(self):
        """The conv-stem tokenizer must cap the sequence length fed to
        self-attention at <= TARGET_TOKENS (<= 256), even for L = 16384."""
        window_size = 16384
        model = build_model("transformer", window_size=window_size, num_classes=NUM_CLASSES)
        x = torch.randn(BATCH, 1, window_size)
        model(x)

        seq_len = model.encoder.last_seq_len
        self.assertIsNotNone(seq_len)
        self.assertGreater(seq_len, 0)
        self.assertLessEqual(seq_len, 256)
        self.assertLessEqual(seq_len, TARGET_TOKENS)
        # the encoder also records the token count it was sized for
        self.assertEqual(model.encoder.num_tokens, seq_len)

    def test_param_count_finite_and_embed_dim_set(self):
        model = build_model("transformer", window_size=16384, num_classes=NUM_CLASSES)
        n_params = sum(p.numel() for p in model.parameters())
        self.assertIsInstance(n_params, int)
        self.assertGreater(n_params, 0)
        self.assertTrue(all(torch.isfinite(p).all() for p in model.parameters()))

        self.assertTrue(hasattr(model.encoder, "embed_dim"))
        self.assertEqual(model.encoder.embed_dim, 128)
        self.assertGreater(model.encoder.embed_dim, 0)

    def test_gradient_flow(self):
        window_size = 2048
        model = build_model("transformer", window_size=window_size, num_classes=NUM_CLASSES)
        x = torch.randn(BATCH, 1, window_size, requires_grad=False)
        labels = torch.randint(0, NUM_CLASSES, (BATCH,))

        out = model(x)
        loss = torch.nn.functional.cross_entropy(out["class_logits"], labels)
        loss = loss + out["health"].mean() + out["anomaly"].mean()

        model.zero_grad()
        loss.backward()

        grad_found = False
        for name, p in model.named_parameters():
            if p.grad is not None and torch.any(p.grad != 0):
                grad_found = True
                break
        self.assertTrue(grad_found, "expected at least one parameter to receive a non-zero gradient")

        # also check the stem (first layer of the encoder) directly receives gradient
        stem_grad = model.encoder.stem.weight.grad
        self.assertIsNotNone(stem_grad)
        self.assertTrue(torch.isfinite(stem_grad).all())


if __name__ == "__main__":
    unittest.main()
