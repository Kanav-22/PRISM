"""
shap_analysis.py - SHAP attribution in the FREQUENCY domain.

Refines attribution.frequency_importance (occlusion) with a principled,
game-theoretic alternative: Kernel SHAP over frequency-BAND features. Each
"feature" is one frequency band; its value in [0, 1] is how much of that band's
rfft energy is kept (1.0 = present, 0.0 = removed). shap.KernelExplainer samples
coalitions of bands, reconstructs the corresponding signal, runs the model, and
fits a weighted linear (Shapley-consistent) explanation of P(class) in terms of
the per-band contributions. The result is directly comparable to the physics
fault-frequency combs (physics_agreement.py / physics/fault_frequencies.py),
exactly like the occlusion attribution it sits alongside.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
import shap
import torch

from config import load_config
from xai.attribution import band_edges, normalize_window, predict_probs


def _make_band_predict_fn(model, x, *, centers, idx, class_idx, device):
    """Build f(masks) -> P(class_idx) for Kernel SHAP over frequency-band masks.

    masks: [m, n_bands] array with entries in [0, 1] (1 = band fully present,
    0 = band fully removed). Reconstruction: start from the window's rfft X,
    scale each band's bins by its mask weight, and leave any leftover bins (not
    covered by any band - e.g. above fmax, or rounding gaps at the edges) at
    their original weight 1.0 so the "background" signal outside the explained
    band range is not perturbed. irfft back to length len(x), normalize exactly
    as in training (attribution.normalize_window), run the model, and return
    P(class_idx) = softmax(class_logits)[class_idx] for every mask row.
    """
    x = np.asarray(x, dtype=np.float32).ravel()
    L = len(x)
    X = np.fft.rfft(x)
    n_bins = X.shape[0]
    n_bands = len(idx)

    # Pre-build a [n_bands, n_bins] membership matrix: 1 where bin b belongs to band k.
    membership = np.zeros((n_bands, n_bins), dtype=np.float64)
    for k, ix in enumerate(idx):
        if len(ix):
            membership[k, ix] = 1.0
    covered = membership.sum(axis=0) > 0  # bins claimed by at least one band

    def f(masks: np.ndarray) -> np.ndarray:
        masks = np.atleast_2d(np.asarray(masks, dtype=np.float64))
        m = masks.shape[0]
        out = np.empty(m, dtype=np.float64)
        batch = np.empty((m, 1, L), dtype=np.float32)
        for r in range(m):
            # per-bin weight: mask value of the band that owns the bin; bins
            # owned by no band keep weight 1.0 (left untouched).
            bin_w = masks[r] @ membership          # [n_bins], sum of mask*membership
            bin_w = np.where(covered, bin_w, 1.0)
            Xr = X * bin_w
            xr = np.fft.irfft(Xr, n=L)
            batch[r, 0, :] = normalize_window(xr)
        with torch.no_grad():
            t = torch.from_numpy(batch).to(device)
            probs = torch.softmax(model(t)["class_logits"], dim=1).cpu().numpy()
        out[:] = probs[:, class_idx]
        return out

    return f


def frequency_shap(model, x, *, fs, class_idx=None, n_bands=24, nsamples=200,
                    device=None, cfg=None):
    """Kernel-SHAP attribution of P(class) over frequency bands.

    Returns (band_centers_hz, shap_values), each a 1-D array of length n_bands.
    shap_values[b] is the Shapley value of band b's presence (mask=1 vs mask=0)
    toward P(class_idx): positive -> that band's energy SUPPORTS the predicted
    (or requested) class, negative -> it works against it.

    Method: features are the n_bands frequency bands (attribution.band_edges,
    fmax = cfg["xai"]["occlusion_fmax_hz"]). The "all-removed" background is an
    all-zeros mask row (np.zeros((1, n_bands))); the explained instance is the
    "all-present" mask (np.ones((1, n_bands))). shap.KernelExplainer perturbs
    coalitions of bands between these two extremes, reconstructs each candidate
    signal via masked-irfft (see _make_band_predict_fn), and returns the
    Shapley decomposition of f(all-present) around f(all-removed) (the
    explainer's expected_value / base_value).
    """
    cfg = cfg or load_config()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    x = np.asarray(x, dtype=np.float32).ravel()
    L = len(x)

    base_probs = predict_probs(model, normalize_window(x), device)
    if class_idx is None:
        class_idx = int(base_probs.argmax())
    class_idx = int(class_idx)

    fmax = float(cfg["xai"]["occlusion_fmax_hz"])
    centers, idx = band_edges(L, fs, int(n_bands), fmax)

    f = _make_band_predict_fn(model, x, centers=centers, idx=idx,
                              class_idx=class_idx, device=device)

    background = np.zeros((1, int(n_bands)), dtype=np.float64)
    instance = np.ones((1, int(n_bands)), dtype=np.float64)

    explainer = shap.KernelExplainer(f, background)
    sv = explainer.shap_values(instance, nsamples=int(nsamples), silent=True)
    sv = np.asarray(sv, dtype=np.float64).reshape(-1)[: int(n_bands)]

    return centers, sv


def top_shap_frequencies(centers, shap_values, *, k=6):
    """The k bands with the largest POSITIVE SHAP value (most support the class).

    Returns a list of (hz, shap_value) tuples, sorted by shap_value descending.
    Bands with non-positive SHAP values are excluded (they do not support the
    class; they are either irrelevant or work against it).
    """
    centers = np.asarray(centers, dtype=float)
    sv = np.asarray(shap_values, dtype=float)
    order = np.argsort(sv)[::-1]
    out = []
    for i in order:
        if sv[i] <= 0:
            break
        out.append((float(centers[i]), float(sv[i])))
        if len(out) >= int(k):
            break
    return out


def explain_shap(model, x, *, fs, class_idx=None, n_bands=24, nsamples=200,
                 device=None, cfg=None):
    """Convenience wrapper: full SHAP frequency explanation as a dict.

    Returns {"class_idx", "centers", "shap_values", "top_frequencies",
    "base_value"} where "base_value" (the explainer's expected_value / f at the
    all-bands-removed background) is included when available.
    """
    cfg = cfg or load_config()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    x = np.asarray(x, dtype=np.float32).ravel()

    base_probs = predict_probs(model, normalize_window(x), device)
    if class_idx is None:
        class_idx = int(base_probs.argmax())
    class_idx = int(class_idx)

    centers, sv = frequency_shap(model, x, fs=fs, class_idx=class_idx,
                                 n_bands=n_bands, nsamples=nsamples,
                                 device=device, cfg=cfg)
    top = top_shap_frequencies(centers, sv, k=6)

    result = {
        "class_idx": class_idx,
        "centers": centers,
        "shap_values": sv,
        "top_frequencies": top,
    }

    # Recompute the base value the same way frequency_shap did, so the dict is
    # self-contained even though KernelExplainer's internal explainer is not
    # returned. This costs one extra forward pass on the all-removed signal.
    fmax = float(cfg["xai"]["occlusion_fmax_hz"])
    L = len(x)
    _, idx = band_edges(L, fs, int(n_bands), fmax)
    f = _make_band_predict_fn(model, x, centers=centers, idx=idx,
                              class_idx=class_idx, device=device)
    base_value = float(f(np.zeros((1, int(n_bands))))[0])
    result["base_value"] = base_value

    return result


def print_shap_explanation(class_names, rep: dict) -> None:
    print("=" * 70)
    print("PRISM_BEST  ::  SHAP frequency-band attribution")
    print("=" * 70)
    name = class_names[rep["class_idx"]] if rep["class_idx"] < len(class_names) \
        else str(rep["class_idx"])
    print(f"explained class : {name.upper()}  (index {rep['class_idx']})")
    if "base_value" in rep:
        print(f"base value      : {rep['base_value']:.4f}  "
              f"(P(class) with all bands removed)")
    print("top SHAP-supporting frequency bands (most positive contribution first):")
    for hz, sv in rep["top_frequencies"]:
        print(f"  {hz:9.1f} Hz   shap={sv:+.4f}")
    print("=" * 70)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("usage: python -m xai.shap_analysis <cwru_file.mat> [ckpt]")
        raise SystemExit(1)

    from ingestion.cwru_loader import load_cwru_file
    from ingestion.resample import resample_signal
    from xai.attribution import load_model

    cfg = load_config()
    ckpt = sys.argv[2] if len(sys.argv) > 2 else cfg["model"]["transfer"]["pretrained"]
    model, ck, dev = load_model(ckpt, cfg=cfg)

    cr = load_cwru_file(sys.argv[1], verbose=False)
    fs = float(cfg["resample"]["model_fs"])
    sig = resample_signal(cr.signal, cr.fs, fs, verbose=False)

    ws = int(ck["window_size"])
    start = len(sig) // 2
    win = sig[start:start + ws]
    if len(win) < ws:
        win = sig[:ws]

    class_names = cfg["classes"]["names"]
    rep = explain_shap(model, win, fs=fs, n_bands=24, nsamples=120, device=dev, cfg=cfg)

    predicted = class_names[rep["class_idx"]] if rep["class_idx"] < len(class_names) \
        else str(rep["class_idx"])
    print(f"[shap_analysis] file={sys.argv[1]}")
    print(f"[shap_analysis] predicted class: {predicted}")
    print("[shap_analysis] top SHAP-supporting frequencies:")
    for hz, sv in rep["top_frequencies"]:
        print(f"    {hz:9.1f} Hz   shap={sv:+.4f}")
    print_shap_explanation(class_names, rep)
