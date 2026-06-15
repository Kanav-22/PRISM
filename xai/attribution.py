"""
attribution.py - shared XAI primitive: WHICH FREQUENCIES drove the model.

Frequency-band occlusion (model-agnostic, directly frequency-resolved): zero each
frequency band of the input, re-normalize as in training, and measure the drop in
the predicted-class probability. A big drop -> that band was important. This is the
canonical "model-important frequencies" signal that physics_agreement.py checks
against the theoretical fault lines, and that shap_analysis.py refines.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
import torch

from config import load_config
from model.architectures.base import build_model


def load_model(ckpt_path, *, cfg=None, device=None):
    """Load a saved PrismModel checkpoint (arch/window_size/num_classes/state_dict)."""
    cfg = cfg or load_config()
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    m = build_model(ck["arch"], window_size=ck["window_size"],
                    num_classes=ck["num_classes"], cfg=cfg)
    m.load_state_dict(ck["state_dict"])
    m.eval()
    dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
    m.to(dev)
    return m, ck, dev


def normalize_window(x: np.ndarray) -> np.ndarray:
    """Per-window zero-mean / unit-std (matches datamodule normalization)."""
    x = np.asarray(x, dtype=np.float32)
    s = float(x.std())
    s = s if s > 1e-12 else 1.0
    return (x - float(x.mean())) / s


@torch.no_grad()
def predict_probs(model, x: np.ndarray, device: str) -> np.ndarray:
    """Softmax class probabilities for one (already-normalized) window."""
    t = torch.from_numpy(np.asarray(x, np.float32)).view(1, 1, -1).to(device)
    return torch.softmax(model(t)["class_logits"], dim=1).cpu().numpy()[0]


def band_edges(L: int, fs: float, n_bands: int, fmax: float | None):
    freqs = np.fft.rfftfreq(L, d=1.0 / fs)
    fmax = fmax or fs / 2.0
    edges = np.linspace(0.0, fmax, n_bands + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    idx = [np.where((freqs >= edges[b]) & (freqs < edges[b + 1]))[0]
           for b in range(n_bands)]
    return centers, idx


def frequency_importance(model, x, *, fs, class_idx=None, n_bands=64,
                         fmax=None, device=None):
    """Occlusion frequency importance.

    Returns (centers_hz, importance, class_idx, base_probs). importance[b] is the
    drop in P(class_idx) when band b is zeroed (clipped at 0 for irrelevance).
    """
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    x = np.asarray(x, dtype=np.float32).ravel()
    L = len(x)
    base_probs = predict_probs(model, normalize_window(x), device)
    if class_idx is None:
        class_idx = int(base_probs.argmax())
    base = float(base_probs[class_idx])

    centers, idx = band_edges(L, fs, n_bands, fmax)
    X = np.fft.rfft(x)
    imp = np.zeros(n_bands, dtype=np.float64)
    for b in range(n_bands):
        if len(idx[b]) == 0:
            continue
        Xb = X.copy()
        Xb[idx[b]] = 0.0
        xb = np.fft.irfft(Xb, n=L)
        p = float(predict_probs(model, normalize_window(xb), device)[class_idx])
        imp[b] = max(0.0, base - p)
    return centers, imp, class_idx, base_probs


def top_frequencies(centers, importance, *, k=6, min_rel=0.05):
    """Top-k important band centers (Hz). Returns list of (hz, importance)."""
    imp = np.clip(np.asarray(importance, dtype=float), 0, None)
    if imp.max() <= 0:
        return []
    thr = min_rel * imp.max()
    order = np.argsort(imp)[::-1]
    return [(float(centers[i]), float(imp[i])) for i in order[:k] if imp[i] >= thr]
