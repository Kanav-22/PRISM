"""
transformer.py - Transformer encoder candidate for 1-D vibration windows.

Contract (see model/architectures/base.py):
  input : float tensor [B, 1, L]   (L = window_size, e.g. 2048 or 16384)
  output: float tensor [B, embed_dim]

Tokenization: a single strided Conv1d "stem" turns the raw waveform into a
bounded number of tokens T. The stride is derived from window_size so that
T = ceil(L / stride) stays <= TARGET_TOKENS (default 256) for any L, including
the largest configured window (16384). This keeps the O(T^2) self-attention
cheap regardless of how long the input window is.

Internal hyperparameters (d_model, n_layers, n_heads, dim_feedforward, dropout,
TARGET_TOKENS, kernel sizes) are this candidate's own architectural design
choices - sane hardcoded defaults, not the config-rule "magic numbers" (those
govern physics/data: rates, geometry, classes, thresholds, channel routing,
paths).

ASCII-only console output.
"""
from __future__ import annotations

import math

import torch
import torch.nn as nn

from model.architectures.base import BaseEncoder, register

# Cap on the number of tokens fed to self-attention, regardless of window_size.
TARGET_TOKENS = 256


def _conv1d_out_length(length: int, kernel_size: int, stride: int, padding: int,
                       dilation: int = 1) -> int:
    """Standard Conv1d output-length formula."""
    return math.floor((length + 2 * padding - dilation * (kernel_size - 1) - 1) / stride + 1)


def _stem_geometry(window_size: int, target_tokens: int = TARGET_TOKENS) -> tuple[int, int, int]:
    """Choose (kernel_size, stride, padding) for the tokenizing Conv1d so the
    resulting token count T <= target_tokens for the given window_size,
    regardless of L (including the largest configured window, e.g. 16384).

    Starts from stride = ceil(L / target_tokens) (the smallest stride that
    could plausibly fit) and increases it until the actual Conv1d output
    length (which depends on kernel/padding rounding) respects the cap.
    """
    stride = max(1, math.ceil(window_size / target_tokens))
    while True:
        kernel_size = min(window_size, max(stride * 2, 1))
        padding = kernel_size // 2
        out_len = _conv1d_out_length(window_size, kernel_size, stride, padding)
        if out_len <= target_tokens:
            return kernel_size, stride, padding
        stride += 1


class _SinusoidalPositionalEncoding(nn.Module):
    """Fixed sinusoidal positional encoding, sized to a maximum sequence length.
    Sliced to the actual token count T at forward time (T <= max_len by design)."""

    def __init__(self, d_model: int, max_len: int):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float32).unsqueeze(1)
        div_term = torch.exp(
            torch.arange(0, d_model, 2, dtype=torch.float32) * (-math.log(10000.0) / d_model)
        )
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term[: pe[:, 1::2].shape[1]])
        self.register_buffer("pe", pe.unsqueeze(0), persistent=False)  # [1, max_len, d_model]

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, T, d_model]
        t = x.shape[1]
        return x + self.pe[:, :t, :]


@register("transformer")
class TransformerEncoder(BaseEncoder):
    """Strided-conv tokenizer -> sinusoidal positional encoding ->
    nn.TransformerEncoder -> mean-pool -> embedding.

    The conv stem caps the token count T at <= TARGET_TOKENS for any
    window_size, so attention stays cheap even at L = 16384.
    """

    def __init__(self, *, window_size: int, cfg: dict | None = None):
        super().__init__()

        d_model = 128
        n_layers = 3
        n_heads = 4
        dim_feedforward = 256
        dropout = 0.1

        self.embed_dim = d_model
        self.window_size = int(window_size)

        # --- tokenizing stem: one strided Conv1d, [B, 1, L] -> [B, d_model, T] ---
        kernel_size, stride, padding = _stem_geometry(self.window_size)

        self.stem_stride = stride
        self.stem = nn.Conv1d(
            in_channels=1,
            out_channels=d_model,
            kernel_size=kernel_size,
            stride=stride,
            padding=padding,
        )
        self.stem_norm = nn.BatchNorm1d(d_model)
        self.stem_act = nn.GELU()

        # Number of tokens the stem produces for the configured window_size.
        # Used to size the (fixed) positional encoding table; actual forward
        # passes slice it to the true T, so other lengths still work.
        self.num_tokens = self._stem_output_length(self.window_size)
        assert self.num_tokens <= TARGET_TOKENS, (
            f"token count {self.num_tokens} exceeds cap {TARGET_TOKENS} "
            f"for window_size={self.window_size}"
        )

        # Positional encoding sized generously (>= num_tokens) so slightly
        # different L (e.g. benchmark smoke tests at other window sizes) still
        # work without re-instantiating the module.
        self.pos_encoding = _SinusoidalPositionalEncoding(d_model, max_len=TARGET_TOKENS * 4)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=n_layers)
        self.final_norm = nn.LayerNorm(d_model)

        # Last observed token-sequence length (set during forward); exposed so
        # tests/diagnostics can confirm the cap holds for any actual input.
        self.last_seq_len: int | None = None

    def _stem_output_length(self, length: int) -> int:
        """Conv1d output length formula for the configured stem geometry."""
        kernel_size = self.stem.kernel_size[0]
        stride = self.stem.stride[0]
        padding = self.stem.padding[0]
        dilation = self.stem.dilation[0]
        return math.floor(
            (length + 2 * padding - dilation * (kernel_size - 1) - 1) / stride + 1
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, 1, L]
        z = self.stem(x)              # [B, d_model, T]
        z = self.stem_norm(z)
        z = self.stem_act(z)
        z = z.transpose(1, 2)         # [B, T, d_model]

        self.last_seq_len = int(z.shape[1])

        z = self.pos_encoding(z)
        z = self.transformer(z)       # [B, T, d_model]
        z = self.final_norm(z)

        emb = z.mean(dim=1)           # mean-pool over tokens -> [B, d_model]
        return emb


if __name__ == "__main__":
    for L in (2048, 16384):
        m = TransformerEncoder(window_size=L)
        x = torch.randn(2, 1, L)
        out = m(x)
        n_params = sum(p.numel() for p in m.parameters())
        print(f"[transformer] L={L} tokens={m.last_seq_len} stride={m.stem_stride} "
              f"params={n_params:,} out={tuple(out.shape)}")
