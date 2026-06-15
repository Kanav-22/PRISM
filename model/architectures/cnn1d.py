"""
cnn1d.py - 1-D CNN encoder candidate for the Phase-3 architecture benchmark.

A compact stack of Conv1d -> BatchNorm1d -> ReLU blocks, each downsampling by 2
(via strided convolution), so the receptive field grows and the sequence length
shrinks geometrically. This makes it cheap for both short (L=2048) and long
(L=16384) windows alike. The first block uses a wide kernel to capture impact
transients (the short, broadband bursts characteristic of bearing faults);
later blocks use small kernels to refine local features as channels widen.
A final global average pool collapses the time axis so the output embedding
has a fixed size [B, embed_dim] regardless of input length L.

Conforms to the BaseEncoder contract in model/architectures/base.py:
    input : float tensor [B, 1, L]
    output: float tensor [B, embed_dim]

ASCII-only console output.
"""
from __future__ import annotations

import torch
import torch.nn as nn

from model.architectures.base import BaseEncoder, register


def _conv_block(in_ch: int, out_ch: int, kernel_size: int, stride: int = 2) -> nn.Sequential:
    """Conv1d -> BatchNorm1d -> ReLU, downsampling by `stride`.

    `padding` is set to keep the block a clean stride-based downsampler
    (kernel_size // 2 keeps the output length close to ceil(L / stride)).
    """
    return nn.Sequential(
        nn.Conv1d(in_ch, out_ch, kernel_size=kernel_size, stride=stride,
                  padding=kernel_size // 2, bias=False),
        nn.BatchNorm1d(out_ch),
        nn.ReLU(inplace=True),
    )


@register("cnn1d")
class CNN1DEncoder(BaseEncoder):
    """1-D CNN encoder: 5 downsampling conv blocks + global average pool.

    Block channel progression: 1 -> 16 -> 32 -> 64 -> 128 -> 128
    Each block halves the sequence length (stride 2), so an input of length L
    is reduced to roughly L / 32 before the adaptive average pool collapses it
    to a single value per channel, yielding a fixed-size embedding for any L.

    The first conv uses a wide kernel (15) to span short impact-transient
    bursts typical of bearing fault impulses; subsequent convs use a smaller
    kernel (5) to refine progressively more abstract, wider-channel features.
    """

    def __init__(self, *, window_size: int, cfg: dict | None = None):
        super().__init__()
        self.embed_dim = 128

        # (out_channels, kernel_size) per block; first kernel is wide to catch
        # impact transients, later ones narrow as channels grow.
        block_specs = [
            (16, 15),
            (32, 11),
            (64, 7),
            (128, 5),
            (128, 5),
        ]

        blocks = []
        in_ch = 1
        for out_ch, k in block_specs:
            blocks.append(_conv_block(in_ch, out_ch, kernel_size=k, stride=2))
            in_ch = out_ch

        self.conv = nn.Sequential(*blocks)
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.flatten = nn.Flatten()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, 1, L] -> conv stack -> [B, 128, L/32] -> pool -> [B, 128, 1]
        z = self.conv(x)
        z = self.pool(z)
        return self.flatten(z)  # [B, embed_dim]
