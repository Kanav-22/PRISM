"""
fusion.py - the reliability-gated MIXTURE OF EXPERTS (Phase 8).

Three co-equal experts (intelligence/experts.py) each emit a per-class score
vector. A GATE turns the operating point's RELIABILITY descriptors into three
weights and the fused verdict is their weighted combination.

  fused = w_physics * s_physics + w_model * s_model + w_dsp * s_dsp

Two gates, same interface:
  analytic_gate - deterministic, explainable cold-start (no training, always
                  available). Each expert's base trust is scaled up/down by its
                  own reliability signal under the current condition.
  GateNet       - a tiny learned network (model/train_gate.py) that replaces the
                  analytic weights once trained; falls back to analytic if absent.

NOVELTY: the gate is CONDITION-AWARE. It does not see the raw signal - it sees how
trustworthy each expert is HERE (well-resolved 1X -> trust physics; low model
anomaly/entropy -> trust the model; strong impulsiveness -> trust DSP), and learns
which expert to believe under which operating condition.

GOVERNANCE: physics is one weighted expert of three, NOT an automatic veto (decided
2026-06-17). Disagreement is always SURFACED in `dissent`, never hidden.

ASCII-only output. All weights/gains are config-driven (config fusion.*).
"""
from __future__ import annotations

import numpy as np

from config import load_config
from intelligence.experts import ExpertResult, fusion_classes

_ISO_ZONE_NORM = {"A": 0.0, "B": 1.0 / 3.0, "C": 2.0 / 3.0, "D": 1.0}


# -----------------------------------------------------------------------------
# reliability features (the gate's input vector)
# -----------------------------------------------------------------------------
def reliability_features(results: dict[str, ExpertResult], *, rpm: float,
                         iso: dict | None = None, cfg: dict | None = None) -> np.ndarray:
    """Assemble the gate input vector in config fusion.reliability_features order.

    Every feature is in [0,1] so the gate sees a consistent scale:
      speed_norm    - shaft speed / campaign max (slow -> physics 1X harder to find)
      shaft_conf    - how cleanly the 1X line resolved (physics reliability)
      model_anomaly - mean anomaly-head score (high -> model out-of-distribution)
      model_entropy - normalized softmax entropy (high -> model unsure)
      sk_peak_norm  - impulsiveness, saturated to [0,1) (DSP reliability)
      iso_zone_norm - ISO 20816 zone A/B/C/D -> 0/0.33/0.67/1.0 (overall severity)
    """
    cfg = cfg or load_config()
    phys = results.get("physics")
    model = results.get("model")
    dsp = results.get("dsp")
    max_rpm = float(cfg["shaft"]["fr_search_band_hz"][1]) * 60.0
    sk_raw = float((dsp.reliability.get("sk_peak_norm", 0.0)) if dsp else 0.0)
    feats = {
        "speed_norm": float(np.clip(rpm / max(max_rpm, 1.0), 0.0, 1.0)),
        "shaft_conf": float(phys.reliability.get("shaft_conf", 0.0)) if phys else 0.0,
        "model_anomaly": float(model.reliability.get("model_anomaly", 1.0)) if (model and model.available) else 1.0,
        "model_entropy": float(model.reliability.get("model_entropy", 1.0)) if (model and model.available) else 1.0,
        "sk_peak_norm": sk_raw / (sk_raw + 1.0),
        "iso_zone_norm": _ISO_ZONE_NORM.get((iso or {}).get("zone"), 0.0),
    }
    order = cfg["fusion"]["reliability_features"]
    return np.array([feats.get(k, 0.0) for k in order], dtype=float)


def _expert_reliability(results: dict[str, ExpertResult]) -> dict[str, float]:
    """One trust scalar in [0,1] per expert, used by the analytic gate."""
    phys = results.get("physics")
    model = results.get("model")
    dsp = results.get("dsp")
    shaft_conf = float(phys.reliability.get("shaft_conf", 0.0)) if phys else 0.0
    if model and model.available:
        # Reliability = low prediction ENTROPY (confident, peaked softmax). The
        # anomaly head is a normal-vs-fault DETECTOR, not an OOD/trust signal - it
        # fires (correctly) on real faults, so it must NOT lower the model's weight.
        # It is still fed to the learned gate as a raw feature to interpret.
        ent = float(model.reliability.get("model_entropy", 1.0))
        model_conf = float(np.clip(1.0 - ent, 0.0, 1.0))
    else:
        model_conf = 0.0
    sk_raw = float(dsp.reliability.get("sk_peak_norm", 0.0)) if dsp else 0.0
    sk_norm = sk_raw / (sk_raw + 1.0)
    return {"physics": shaft_conf, "model": model_conf, "dsp": sk_norm}


# -----------------------------------------------------------------------------
# gates
# -----------------------------------------------------------------------------
def analytic_gate(results: dict[str, ExpertResult], cfg: dict | None = None) -> dict[str, float]:
    """Deterministic cold-start weights: base trust scaled by reliability.

      w_i = base_i * (1 + gain * (2*rel_i - 1))     (rel_i in [0,1], centered)
    An unavailable expert gets weight 0; the rest are renormalized to sum 1.
    """
    cfg = cfg or load_config()
    acfg = cfg["fusion"]["analytic"]
    base = acfg["base_weights"]
    gain = float(acfg["reliability_gain"])
    rel = _expert_reliability(results)
    w = {}
    for name in cfg["fusion"]["experts"]:
        r = results.get(name)
        if r is None or not r.available:
            w[name] = 0.0
            continue
        w[name] = max(0.0, float(base[name]) * (1.0 + gain * (2.0 * rel[name] - 1.0)))
    s = sum(w.values())
    if s <= 0:  # no expert available -> uniform over present experts
        present = [n for n in w if results.get(n) and results[n].available]
        return {n: (1.0 / len(present) if n in present else 0.0) for n in w} if present \
            else {n: 1.0 / len(w) for n in w}
    return {n: v / s for n, v in w.items()}


class GateNet:
    """Tiny learned gate: reliability features -> softmax over the 3 experts.
    Kept deliberately small (config fusion.gatenet.hidden) - limited fault data."""

    def __init__(self, n_features: int, hidden: int, n_experts: int, dropout: float = 0.1):
        import torch.nn as nn
        self.net = nn.Sequential(
            nn.Linear(n_features, hidden), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(hidden, n_experts),
        )
        self.n_features = n_features
        self.n_experts = n_experts

    def weights(self, features: np.ndarray):
        import torch
        self.net.eval()
        with torch.no_grad():
            x = torch.from_numpy(np.asarray(features, dtype=np.float32)).unsqueeze(0)
            w = torch.softmax(self.net(x), dim=1).squeeze(0).numpy()
        return w


def load_gate(cfg: dict | None = None):
    """Load the trained GateNet if config selects 'learned' and a checkpoint exists.
    Returns a GateNet or None (None -> caller uses analytic_gate)."""
    cfg = cfg or load_config()
    if cfg["fusion"].get("gate") != "learned":
        return None
    from pathlib import Path
    ckpt = Path(cfg["fusion"]["gate_checkpoint"])
    if not ckpt.exists():
        return None
    try:
        import torch
        blob = torch.load(ckpt, map_location="cpu")
        gcfg = cfg["fusion"]["gatenet"]
        gate = GateNet(n_features=len(cfg["fusion"]["reliability_features"]),
                       hidden=int(gcfg["hidden"]), n_experts=len(cfg["fusion"]["experts"]),
                       dropout=float(gcfg["dropout"]))
        gate.net.load_state_dict(blob["state_dict"])
        return gate
    except Exception:  # noqa: BLE001 - any failure -> analytic fallback
        return None


# -----------------------------------------------------------------------------
# fuse
# -----------------------------------------------------------------------------
def fuse(results: dict[str, ExpertResult], *, rpm: float, iso: dict | None = None,
         cfg: dict | None = None, gate: "GateNet | None" = None) -> dict:
    """Combine the experts into one fused verdict + surfaced dissent.

    Returns a JSON-able dict:
      {verdict, confidence, classes, scores, weights, method,
       experts:[per-expert call+scores], dissent:[experts disagreeing with fused]}
    """
    cfg = cfg or load_config()
    classes = fusion_classes(cfg)
    experts_order = cfg["fusion"]["experts"]
    feats = reliability_features(results, rpm=rpm, iso=iso, cfg=cfg)

    if gate is None and cfg["fusion"].get("gate") == "learned":
        gate = load_gate(cfg)

    if gate is not None:
        raw_w = gate.weights(feats)
        weights = {n: float(w) for n, w in zip(experts_order, raw_w)}
        # zero-out unavailable experts and renormalize
        for n in experts_order:
            r = results.get(n)
            if r is None or not r.available:
                weights[n] = 0.0
        s = sum(weights.values())
        weights = {n: (v / s if s > 0 else 0.0) for n, v in weights.items()}
        method = "learned"
    else:
        weights = analytic_gate(results, cfg)
        method = "analytic"

    fused = np.zeros(len(classes), dtype=float)
    for n in experts_order:
        r = results.get(n)
        if r is None or not r.available:
            continue
        fused += weights[n] * np.asarray(r.scores, dtype=float)
    total = fused.sum()
    fused = fused / total if total > 0 else np.full(len(classes), 1.0 / len(classes))
    vi = int(np.argmax(fused))
    verdict, confidence = classes[vi], float(fused[vi])

    dissent = []
    for n in experts_order:
        r = results.get(n)
        if r is None or not r.available:
            continue
        if r.verdict != verdict:
            dissent.append({"expert": n, "verdict": r.verdict,
                            "confidence": round(float(r.confidence), 4),
                            "weight": round(float(weights[n]), 4)})

    return {
        "verdict": verdict,
        "confidence": round(confidence, 4),
        "classes": classes,
        "scores": {c: round(float(s), 4) for c, s in zip(classes, fused)},
        "weights": {n: round(float(w), 4) for n, w in weights.items()},
        "method": method,
        "reliability_features": {k: round(float(v), 4)
                                 for k, v in zip(cfg["fusion"]["reliability_features"], feats)},
        "experts": [results[n].as_dict(classes) for n in experts_order if n in results],
        "dissent": dissent,
    }
