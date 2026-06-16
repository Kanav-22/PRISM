"""
counterfactual.py - the COUNTERFACTUAL explanation: what is the MINIMAL change
to this window that would make the model read HEALTHY ('normal')?

This is the most physics-compelling XAI signal: a small, sparse, additive
perturbation `delta` is optimized (gradient descent on the normalized window)
so the model flips its prediction to 'normal' while staying minimal (L1-sparse).
We then ask WHERE that change concentrates in frequency -- if it lands on the
fault frequencies (BPFI/BPFO/BSF/...), the model's notion of "what makes this
window faulty" agrees with physics; if it lands elsewhere (e.g. a structural
resonance band), that disagreement is itself useful and is surfaced.

Reuses xai.attribution primitives: normalize_window (the model's input
distribution), predict_probs, load_model, band_edges (frequency binning).

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F

from config import load_config
from xai.attribution import normalize_window, predict_probs, load_model, band_edges


def counterfactual(model, x, *, fs, target_index=None, steps=None, l1=None,
                   lr=0.01, device=None, cfg=None) -> dict:
    """Gradient-based minimal counterfactual: smallest additive change that
    flips the model's prediction to `target_index` (default: 'normal').

    Optimizes delta (same shape as the normalized window, requires_grad) with
    Adam to minimize:
        CrossEntropy(model((xn + delta))["class_logits"], target_index)
        + l1 * mean(|delta|)
    Stops early once argmax(class_logits) == target_index.

    Returns a dict documenting the original prediction, whether/how fast the
    flip succeeded, the perturbation itself, its relative size, and WHERE
    (which frequency bands) it concentrates -- the physics-comparable part.
    """
    cfg = cfg or load_config()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")

    names = list(cfg["classes"]["names"])
    if target_index is None:
        target_index = int(names.index("normal"))
    target_index = int(target_index)

    steps = int(steps if steps is not None else cfg["xai"]["counterfactual_steps"])
    l1 = float(l1 if l1 is not None else cfg["xai"]["counterfactual_l1"])

    x = np.asarray(x, dtype=np.float32).ravel()
    L = len(x)
    xn = normalize_window(x)

    base_probs = predict_probs(model, xn, device)
    original_class = int(base_probs.argmax())

    xn_t = torch.from_numpy(xn).to(device).view(1, 1, -1)
    delta = torch.zeros_like(xn_t, requires_grad=True)
    target_t = torch.tensor([target_index], dtype=torch.long, device=device)

    opt = torch.optim.Adam([delta], lr=lr)

    success = False
    steps_used = steps
    final_target_prob = float(base_probs[target_index])

    for step in range(steps):
        opt.zero_grad()
        out = model(xn_t + delta)
        logits = out["class_logits"]
        loss = F.cross_entropy(logits, target_t) + l1 * delta.abs().mean()
        loss.backward()
        opt.step()

        with torch.no_grad():
            probs = torch.softmax(model(xn_t + delta)["class_logits"], dim=1)[0]
            final_target_prob = float(probs[target_index])
            pred = int(probs.argmax())
        if pred == target_index:
            success = True
            steps_used = step + 1
            break

    delta_np = delta.detach().cpu().numpy().reshape(-1).astype(np.float64)

    xn_norm = float(np.linalg.norm(xn.astype(np.float64)))
    delta_norm = float(np.linalg.norm(delta_np))
    rel_l2_change = delta_norm / xn_norm if xn_norm > 1e-12 else float(delta_norm > 0)

    n_bands = int(cfg["xai"]["occlusion_bands"])
    fmax = cfg["xai"]["occlusion_fmax_hz"]
    centers, idx = band_edges(L, fs, n_bands, fmax)
    D = np.fft.rfft(delta_np)
    mag = np.abs(D)
    band_mag = np.zeros(n_bands, dtype=np.float64)
    for b in range(n_bands):
        if len(idx[b]) > 0:
            band_mag[b] = float(mag[idx[b]].mean())

    order = np.argsort(band_mag)[::-1]
    top_changed_freqs = [(float(centers[i]), float(band_mag[i]))
                         for i in order[:6] if band_mag[i] > 0.0]

    return {
        "original_class": original_class,
        "original_probs": [float(p) for p in base_probs],
        "target_index": target_index,
        "success": bool(success),
        "steps_used": int(steps_used),
        "final_target_prob": float(final_target_prob),
        "delta": delta_np,
        "rel_l2_change": float(rel_l2_change),
        "change_spectrum": (centers, band_mag),
        "top_changed_freqs": top_changed_freqs,
    }


def print_counterfactual(rep) -> None:
    """ASCII summary of a counterfactual report."""
    cfg = load_config()
    names = list(cfg["classes"]["names"])
    orig = names[rep["original_class"]] if rep["original_class"] < len(names) else str(rep["original_class"])
    targ = names[rep["target_index"]] if rep["target_index"] < len(names) else str(rep["target_index"])

    print("=" * 70)
    print("COUNTERFACTUAL EXPLANATION - minimal change to read HEALTHY")
    print("=" * 70)
    print(f"Original prediction : {orig} (class {rep['original_class']})")
    print(f"Target prediction   : {targ} (class {rep['target_index']})")
    status = "SUCCESS" if rep["success"] else "DID NOT FLIP within step budget"
    print(f"Flip status         : {status}")
    print(f"Steps used          : {rep['steps_used']}")
    print(f"Final P({targ})".ljust(20) + f": {rep['final_target_prob']:.4f}")
    print(f"Relative L2 change  : {rep['rel_l2_change'] * 100.0:.3f} % of window energy")
    print("-" * 70)
    print("Where the minimal change concentrates (top changed frequency bands):")
    if rep["top_changed_freqs"]:
        for hz, m in rep["top_changed_freqs"]:
            print(f"  ~{hz:9.1f} Hz   change-magnitude {m:.5g}")
    else:
        print("  (no concentrated change found - perturbation is ~uniform/zero)")
    print("-" * 70)
    print("Compare these bands to the physics fault frequencies (BPFI/BPFO/BSF/FTF):")
    print("  if they line up -> model agrees with physics; if not -> surfaced disagreement.")
    print("=" * 70)


if __name__ == "__main__":
    import sys
    from ingestion.cwru_loader import load_cwru_file
    from ingestion.resample import resample_signal

    if len(sys.argv) < 2:
        print("usage: python -m xai.counterfactual <cwru_file.mat> [ckpt]")
        raise SystemExit(1)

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

    rep = counterfactual(model, win, fs=fs, cfg=cfg, device=dev)
    print_counterfactual(rep)
