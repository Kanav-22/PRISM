"""
base.py - the model contract: encoder interface, registry, and PrismModel.

Nothing about the architecture is assumed (Project Guide rule). Every candidate
implements BaseEncoder (waveform [B, 1, L] -> embedding [B, embed_dim]) and
self-registers via @register("name"). The benchmark builds each by name, trains it
under cross-condition validation, and the winner is frozen into config.

A tiny built-in "mlp" encoder is always available so the framework is testable
without the candidate architectures present.

ASCII-only console output.
"""
from __future__ import annotations

import warnings

import torch
import torch.nn as nn

# benign torch internal notice for TransformerEncoder(norm_first=True); not actionable
warnings.filterwarnings("ignore", message=".*enable_nested_tensor.*")

from config import load_config
from model.heads import MultiHead

# name -> encoder class
ARCHITECTURES: dict[str, type] = {}


def register(name: str):
    """Decorator: register an encoder class under `name`."""
    def deco(cls):
        ARCHITECTURES[name] = cls
        return cls
    return deco


class BaseEncoder(nn.Module):
    """Encode a single-channel waveform into a fixed-length embedding.

    Contract:
      input : float tensor [B, 1, L]   (B windows of length L = window_size)
      output: float tensor [B, embed_dim]
    Subclasses MUST set self.embed_dim (int) and implement forward().
    Constructor signature MUST be (self, *, window_size: int, cfg: dict).
    """
    embed_dim: int

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # pragma: no cover
        raise NotImplementedError


@register("mlp")
class MLPEncoder(BaseEncoder):
    """Trivial reference encoder (downsample -> MLP). Keeps the framework testable;
    not a serious candidate."""
    def __init__(self, *, window_size: int, cfg: dict | None = None):
        super().__init__()
        self.embed_dim = 64
        self.pool = nn.AdaptiveAvgPool1d(256)
        self.net = nn.Sequential(
            nn.Flatten(), nn.Linear(256, 128), nn.ReLU(),
            nn.Linear(128, self.embed_dim), nn.ReLU(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(self.pool(x))


def _ensure_candidates_imported() -> None:
    """Import candidate architecture modules so their @register runs. Missing
    modules are ignored (they may not be built yet)."""
    for mod in ("cnn1d", "tcn", "transformer"):
        if mod in [n for n in ARCHITECTURES]:
            continue
        try:
            __import__(f"model.architectures.{mod}")
        except ImportError:
            pass


def build_encoder(name: str, *, window_size: int, cfg: dict | None = None) -> BaseEncoder:
    cfg = cfg or load_config()
    if name not in ARCHITECTURES:
        _ensure_candidates_imported()
    if name not in ARCHITECTURES:
        raise KeyError(
            f"unknown architecture '{name}'; available: {sorted(ARCHITECTURES)}")
    return ARCHITECTURES[name](window_size=window_size, cfg=cfg)


class PrismModel(nn.Module):
    """Encoder + 3-head output (class / health index / anomaly)."""
    def __init__(self, encoder: BaseEncoder, num_classes: int):
        super().__init__()
        self.encoder = encoder
        self.heads = MultiHead(encoder.embed_dim, num_classes)

    def forward(self, x: torch.Tensor) -> dict:
        return self.heads(self.encoder(x))


def build_model(name: str, *, window_size: int, num_classes: int,
                cfg: dict | None = None) -> PrismModel:
    enc = build_encoder(name, window_size=window_size, cfg=cfg)
    return PrismModel(enc, num_classes)


def available_architectures() -> list[str]:
    _ensure_candidates_imported()
    return sorted(ARCHITECTURES)


def _demo() -> None:
    cfg = load_config()
    ws = int(cfg["windowing"]["window_size"])
    nc = int(cfg["classes"]["num_classes"])
    print(f"[base] available architectures: {available_architectures()}")
    for name in available_architectures():
        m = build_model(name, window_size=ws, num_classes=nc, cfg=cfg)
        out = m(torch.randn(2, 1, ws))
        n_params = sum(p.numel() for p in m.parameters())
        print(f"[base] {name:12s} params={n_params:,} "
              f"class={tuple(out['class_logits'].shape)} "
              f"health={tuple(out['health'].shape)} anomaly={tuple(out['anomaly'].shape)}")


if __name__ == "__main__":
    # Import the package module (not this __main__ copy) so the registry that the
    # candidate architectures register into is the one we read.
    from model.architectures.base import _demo as demo
    demo()
