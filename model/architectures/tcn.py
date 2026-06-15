"""
tcn.py - Temporal Convolutional Network (TCN) encoder candidate.

A dilated-causal-style 1-D conv stack: an initial strided "stem" downsamples the
raw waveform so the dilated residual blocks operate on a manageable sequence
length, then exponentially-increasing dilations (1, 2, 4, 8, ...) grow the
receptive field to cover the full window. Global average pooling collapses the
sequence to a fixed-size embedding regardless of window_size.

Conforms to the BaseEncoder contract in model/architectures/base.py:
  input : float tensor [B, 1, L]
  output: float tensor [B, embed_dim]

ASCII-only console output.
"""
from __future__ import annotations

import torch
import torch.nn as nn

from model.architectures.base import BaseEncoder, register


def _same_pad(kernel_size: int, dilation: int) -> int:
    """Padding that preserves sequence length for an odd kernel with given dilation."""
    return ((kernel_size - 1) * dilation) // 2


class _ResidualBlock(nn.Module):
    """Two dilated convs (Conv1d -> ReLU -> Dropout) x2, plus a residual path.

    The residual path is a 1x1 conv when the channel count changes, else identity.
    Padding is chosen to preserve the sequence length so the block stack can be
    chained arbitrarily without shrinking the signal (beyond the stem's pooling).
    """

    def __init__(self, in_ch: int, out_ch: int, kernel_size: int, dilation: int,
                 dropout: float):
        super().__init__()
        pad = _same_pad(kernel_size, dilation)
        self.conv1 = nn.Conv1d(in_ch, out_ch, kernel_size,
                               padding=pad, dilation=dilation)
        self.relu1 = nn.ReLU()
        self.drop1 = nn.Dropout(dropout)

        self.conv2 = nn.Conv1d(out_ch, out_ch, kernel_size,
                               padding=pad, dilation=dilation)
        self.relu2 = nn.ReLU()
        self.drop2 = nn.Dropout(dropout)

        self.downsample = (nn.Conv1d(in_ch, out_ch, kernel_size=1)
                           if in_ch != out_ch else nn.Identity())
        self.relu_out = nn.ReLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = self.downsample(x)

        h = self.drop1(self.relu1(self.conv1(x)))
        h = self.drop2(self.relu2(self.conv2(h)))

        # Defensive length match: "same" padding keeps lengths equal for odd
        # kernels, but guard against any off-by-one so blocks chain safely for
        # any input length L (including odd-ish values like 3000).
        if h.shape[-1] != residual.shape[-1]:
            min_len = min(h.shape[-1], residual.shape[-1])
            h = h[..., :min_len]
            residual = residual[..., :min_len]

        return self.relu_out(h + residual)


@register("tcn")
class TCNEncoder(BaseEncoder):
    """Dilated-residual TCN encoder.

    Stem: a strided conv (stride 4) followed by a stride-2 max pool downsamples
    the raw waveform by ~8x before the dilated stack, keeping compute modest even
    for L up to 16384.

    Stack: a sequence of residual blocks with exponentially increasing dilation
    (1, 2, 4, 8, 16, 32) so the receptive field grows to cover the (downsampled)
    window. See `_receptive_field` for the arithmetic.

    Head: AdaptiveAvgPool1d(1) + flatten -> fixed-size embedding for any L.
    """

    # Internal hyperparameters (this candidate's own design choices - not
    # config-rule "magic numbers"; they are architecture internals, frozen here).
    _STEM_CHANNELS = 32
    _CHANNELS = 48
    _KERNEL_SIZE = 5
    _NUM_BLOCKS = 6          # dilations: 1, 2, 4, 8, 16, 32
    _DROPOUT = 0.1

    def __init__(self, *, window_size: int, cfg: dict | None = None):
        super().__init__()
        self.embed_dim = 128
        self.window_size = int(window_size)

        # --- Stem: strided downsampling before the (expensive) dilated stack ---
        # Conv1d stride=4 then MaxPool1d stride=2 -> ~8x length reduction, so a
        # window of 16384 becomes ~2048 going into the dilated blocks: fast and
        # still long enough to retain fault-frequency content.
        stem_kernel = 9
        self.stem = nn.Sequential(
            nn.Conv1d(1, self._STEM_CHANNELS, kernel_size=stem_kernel,
                      stride=4, padding=stem_kernel // 2),
            nn.ReLU(),
            nn.MaxPool1d(kernel_size=3, stride=2, padding=1),
        )

        # --- Dilated residual stack: exponentially increasing dilation ---
        blocks = []
        in_ch = self._STEM_CHANNELS
        for i in range(self._NUM_BLOCKS):
            dilation = 2 ** i  # 1, 2, 4, 8, 16, 32
            blocks.append(_ResidualBlock(
                in_ch, self._CHANNELS, kernel_size=self._KERNEL_SIZE,
                dilation=dilation, dropout=self._DROPOUT,
            ))
            in_ch = self._CHANNELS
        self.tcn_stack = nn.Sequential(*blocks)

        # --- Head: global average pool -> fixed-size embedding ---
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.proj = nn.Sequential(
            nn.Flatten(),
            nn.Linear(self._CHANNELS, self.embed_dim),
            nn.ReLU(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.stem(x)            # [B, stem_channels, L/~8]
        h = self.tcn_stack(h)       # [B, channels, L/~8]  (length preserved by "same" padding)
        h = self.pool(h)            # [B, channels, 1]
        return self.proj(h)         # [B, embed_dim]

    def receptive_field(self) -> int:
        """Receptive field (in stem-output samples) of the dilated stack.

        Each residual block contributes two convolutions of the same kernel size
        and dilation; each conv adds (kernel_size - 1) * dilation to the field.
        Summed across exponentially increasing dilations 2**0 .. 2**(N-1):
            sum_{i=0}^{N-1} 2 * (K - 1) * 2**i  =  2*(K-1) * (2**N - 1)
        plus 1 for the single input sample at the center.
        """
        k, n = self._KERNEL_SIZE, self._NUM_BLOCKS
        return 2 * (k - 1) * (2 ** n - 1) + 1


if __name__ == "__main__":
    # Small smoke check (ASCII-only output).
    for L in (2048, 4096, 16384):
        m = TCNEncoder(window_size=L)
        x = torch.randn(2, 1, L)
        out = m(x)
        n_params = sum(p.numel() for p in m.parameters())
        print(f"[tcn] L={L:6d} out={tuple(out.shape)} params={n_params:,} "
              f"receptive_field(stem-domain)={m.receptive_field()}")
