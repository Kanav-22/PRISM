"""
train_gate.py - train the learned, condition-aware FUSION GATE (Phase 8).

The three experts (intelligence/experts.py) are FIXED; this trains only the tiny
GateNet (intelligence/fusion.GateNet) that turns each recording's reliability
descriptors into expert weights, so the WEIGHTED expert verdict best matches the
true label. This is stacked generalization (a meta-learner over frozen experts).

  features (reliability, 6-dim)  --GateNet-->  softmax weights (3)
  fused = sum_i weight_i * expert_scores_i        (each expert_scores_i a prob vec)
  loss  = NLL(fused, true_label)                  (experts are NOT differentiated)

ANTI-LEAKAGE (project rule): evaluation is CROSS-CONDITION leave-one-group-out
(reuse the split level used everywhere else), never a random split - the gate must
generalize to operating conditions it did not see.

IMPORTANT CAVEAT (read before flipping config fusion.gate to 'learned'): the gate
must be trained with the SAME experts it will serve. The served model is the
ZHT1-TRANSFERRED checkpoint (fine-tuned on ZHT1's classes only). On CWRU that model
is OUT OF ITS TRANSFER DOMAIN, so the CWRU model-expert predictions are degraded and
a gate learned from CWRU just learns to distrust the model - which would wrongly
distrust the (excellent) model on real ZHT1 data. So:
  - The ANALYTIC gate is the shipping default (config fusion.gate: analytic).
  - Train the LEARNED gate on REPRESENTATIVE data (ZHT1 fault recordings, same served
    model) before switching it on. CWRU runs here are an ILLUSTRATIVE scaffold only.
This is surfaced at runtime as a warning whenever CWRU rows use the transferred model.

GOVERNANCE: the gate weights three CO-EQUAL experts; physics has no veto. Honest
reporting: the held-out macro-F1 (learned vs the analytic cold-start baseline) is
printed; nothing is claimed beyond what is observed.

Run from repo root:
  python -m model.train_gate                 # full CWRU (+ ZHT1 fault data if any)
  python -m model.train_gate --max-cwru 20   # quick smoke
ASCII-only console output.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from config import load_config, resolve_path
from intelligence.experts import ExpertInput, fusion_classes, run_experts
from intelligence.fusion import GateNet, analytic_gate, reliability_features
from physics import fault_frequencies as ff


def _macro_f1(y_true: np.ndarray, y_pred: np.ndarray, n_classes: int) -> float:
    f1s = []
    for c in range(n_classes):
        tp = int(np.sum((y_pred == c) & (y_true == c)))
        fp = int(np.sum((y_pred == c) & (y_true != c)))
        fn = int(np.sum((y_pred != c) & (y_true == c)))
        if tp == 0 and (fp + fn) == 0:
            continue  # class absent from this fold
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
    return float(np.mean(f1s)) if f1s else 0.0


# -----------------------------------------------------------------------------
# build per-recording expert features (the meta-learner's training table)
# -----------------------------------------------------------------------------
def _cwru_geometry(cfg: dict) -> ff.BearingGeometry:
    b = cfg["cwru"]["bearing"]
    return ff.BearingGeometry(Nb=int(b["Nb"]), Bd=float(b["Bd"]), Pd=float(b["Pd"]),
                              theta_deg=float(b["theta_deg"]), estimated=False,
                              part_number="CWRU SKF 6205")


def _collect_cwru(cfg: dict, max_files: int | None, verbose: bool) -> list[dict]:
    from ingestion.cwru_loader import load_cwru_file
    from ingestion.resample import resample_signal
    classes = fusion_classes(cfg)
    model_fs = float(cfg["resample"]["model_fs"])
    geom = _cwru_geometry(cfg)
    rpm_default = float(cfg["cwru"]["rpm_default"])
    directory = resolve_path("paths.cwru_dir", cfg=cfg)
    files = sorted(Path(directory).glob("*.mat"))
    if max_files:
        files = files[:max_files]
    rows: list[dict] = []
    for i, f in enumerate(files):
        cr = load_cwru_file(f, verbose=False)
        if cr.label is None or cr.label not in classes:
            continue
        sig = resample_signal(cr.signal, cr.fs, model_fs, verbose=False)
        rpm = float(cr.rpm) if cr.rpm else rpm_default
        inp = ExpertInput(signal=sig, fs=model_fs, rpm=rpm, geom=geom, cfg=cfg)
        results = run_experts(inp)
        rows.append(_row(results, classes, cfg, rpm=rpm, iso=None,
                         label=classes.index(cr.label),
                         group=_cwru_group(f.stem), source=str(f)))
        if verbose:
            print(f"[train_gate] CWRU {i + 1}/{len(files)} {f.stem} -> {cr.label}")
    return rows


def _cwru_group(stem: str) -> str:
    tail = stem.rsplit("_", 1)
    return tail[1] if len(tail) == 2 and tail[1].isdigit() else "0"


def _collect_zht1(cfg: dict, verbose: bool) -> list[dict]:
    """ZHT1 physics-labelled recordings (skipped silently if no fault data yet)."""
    try:
        from model.datamodule import build_zht1_recordings  # gated -> raises if normal-only
        from ingestion.manifest import read_manifest
        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
    except Exception:  # noqa: BLE001
        return []
    classes = fusion_classes(cfg)
    model_fs = float(cfg["resample"]["model_fs"])
    group_key = cfg["model"]["cross_condition"]["zht1_group"]
    try:
        rows_in = [r for r in read_manifest() if r.get("health_state") in classes]
        if not rows_in or {r["health_state"] for r in rows_in} <= {"normal"}:
            return []  # gated: no fault data
    except Exception:  # noqa: BLE001
        return []
    rows: list[dict] = []
    for r in rows_in:
        rec = load_oros(r["oros_file"], verbose=False)
        acc = rec.channel(cfg["routing"]["model"][0])
        sig = resample_signal(acc, rec.fs, model_fs, verbose=False)
        rpm = float(r.get("speed_rpm") or 0.0)
        if rpm <= 0:
            continue
        inp = ExpertInput(signal=sig, fs=model_fs, rpm=rpm, cfg=cfg)
        results = run_experts(inp)
        group = str(r.get("speed_rpm") if group_key == "speed" else r.get("load"))
        rows.append(_row(results, classes, cfg, rpm=rpm, iso=None,
                         label=classes.index(r["health_state"]),
                         group="zht1_" + group, source=r["oros_file"]))
        if verbose:
            print(f"[train_gate] ZHT1 {Path(r['oros_file']).name} -> {r['health_state']}")
    return rows


def _row(results, classes, cfg, *, rpm, iso, label, group, source) -> dict:
    feats = reliability_features(results, rpm=rpm, iso=iso, cfg=cfg)
    experts = cfg["fusion"]["experts"]
    scores = np.stack([np.asarray(results[e].scores, dtype=float) for e in experts])  # (3, K)
    return {"features": feats, "scores": scores, "label": int(label),
            "group": group, "source": source}


def collect_features(cfg: dict, *, max_cwru=None, include_zht1=True,
                     verbose=False) -> list[dict]:
    rows = _collect_cwru(cfg, max_cwru, verbose)
    if include_zht1:
        rows += _collect_zht1(cfg, verbose)
    return rows


# -----------------------------------------------------------------------------
# train / evaluate the GateNet
# -----------------------------------------------------------------------------
def _fit_gate(F: np.ndarray, S: np.ndarray, y: np.ndarray, cfg: dict) -> GateNet:
    import torch
    gcfg = cfg["fusion"]["gatenet"]
    torch.manual_seed(int(gcfg["seed"]))
    gate = GateNet(n_features=F.shape[1], hidden=int(gcfg["hidden"]),
                   n_experts=S.shape[1], dropout=float(gcfg["dropout"]))
    opt = torch.optim.Adam(gate.net.parameters(), lr=float(gcfg["lr"]),
                           weight_decay=float(gcfg["weight_decay"]))
    Ft = torch.from_numpy(F.astype(np.float32))
    St = torch.from_numpy(S.astype(np.float32))            # (N, E, K)
    yt = torch.from_numpy(y.astype(np.int64))
    gate.net.train()
    for _ in range(int(gcfg["epochs"])):
        opt.zero_grad()
        w = torch.softmax(gate.net(Ft), dim=1)             # (N, E)
        fused = torch.einsum("ne,nek->nk", w, St)          # (N, K)
        loss = -torch.log(fused.gather(1, yt.unsqueeze(1)).squeeze(1) + 1e-9).mean()
        loss.backward()
        opt.step()
    return gate


def _predict(gate: GateNet, F: np.ndarray, S: np.ndarray) -> np.ndarray:
    preds = []
    for i in range(len(F)):
        w = gate.weights(F[i])                              # (E,)
        fused = (w[:, None] * S[i]).sum(axis=0)
        preds.append(int(np.argmax(fused)))
    return np.array(preds)


def _analytic_preds(rows: list[dict], cfg: dict) -> np.ndarray:
    """Baseline: the analytic cold-start gate (no learning)."""
    from intelligence.experts import ExpertResult
    experts = cfg["fusion"]["experts"]
    classes = fusion_classes(cfg)
    preds = []
    for r in rows:
        # reconstruct minimal ExpertResults to drive analytic_gate (reliability
        # is embedded in features; rebuild the trust scalars it needs)
        results = {}
        for ei, e in enumerate(experts):
            results[e] = ExpertResult(e, True, r["scores"][ei], classes[int(np.argmax(r["scores"][ei]))],
                                      float(np.max(r["scores"][ei])), _rel_for(e, r, cfg))
        w = analytic_gate(results, cfg)
        fused = sum(w[e] * r["scores"][ei] for ei, e in enumerate(experts))
        preds.append(int(np.argmax(fused)))
    return np.array(preds)


def _rel_for(expert: str, row: dict, cfg: dict) -> dict:
    """Pull the reliability signals the analytic gate reads back out of the
    feature vector (so the baseline uses the same numbers)."""
    order = cfg["fusion"]["reliability_features"]
    fv = {k: float(v) for k, v in zip(order, row["features"])}
    if expert == "physics":
        return {"shaft_conf": fv.get("shaft_conf", 0.0)}
    if expert == "model":
        return {"model_anomaly": fv.get("model_anomaly", 1.0),
                "model_entropy": fv.get("model_entropy", 1.0)}
    sk = fv.get("sk_peak_norm", 0.0)
    return {"sk_peak_norm": sk / (1.0 - sk) if sk < 1.0 else 10.0}  # invert the saturation


def main():
    ap = argparse.ArgumentParser(description="train the fusion gate (Phase 8)")
    ap.add_argument("--max-cwru", type=int, default=None, help="cap CWRU files (smoke)")
    ap.add_argument("--no-zht1", action="store_true", help="skip ZHT1 recordings")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    classes = fusion_classes(cfg)
    n_classes = len(classes)

    try:
        from model.serving import resolve_serve_checkpoint
        _, _served_stage = resolve_serve_checkpoint(cfg)
    except Exception:  # noqa: BLE001
        _served_stage = None
    if _served_stage == "transferred":
        print("[train_gate] WARNING: served model is ZHT1-TRANSFERRED. On CWRU it is "
              "out of domain, so a CWRU-trained gate is ILLUSTRATIVE only - do NOT "
              "deploy it (config fusion.gate stays 'analytic'). Train on ZHT1 fault "
              "data for a deployable learned gate. See the module docstring.")

    print("[train_gate] collecting per-recording expert features...")
    rows = collect_features(cfg, max_cwru=args.max_cwru,
                            include_zht1=not args.no_zht1, verbose=not args.quiet)
    if len(rows) < 4:
        print(f"[train_gate] FAIL: only {len(rows)} usable recordings; need more data.")
        return
    F = np.stack([r["features"] for r in rows])
    S = np.stack([r["scores"] for r in rows])
    y = np.array([r["label"] for r in rows])
    groups = np.array([r["group"] for r in rows])
    print(f"[train_gate] {len(rows)} recordings, {len(set(groups))} cross-condition "
          f"groups, classes present={sorted(set(y.tolist()))}")

    # honest cross-condition leave-one-group-out evaluation
    learned_f1, base_f1 = [], []
    for g in sorted(set(groups.tolist())):
        te = groups == g
        tr = ~te
        if te.sum() == 0 or tr.sum() == 0 or len(set(y[tr].tolist())) < 2:
            continue
        gate = _fit_gate(F[tr], S[tr], y[tr], cfg)
        lp = _predict(gate, F[te], S[te])
        bp = _analytic_preds([rows[i] for i in np.where(te)[0]], cfg)
        lf, bf = _macro_f1(y[te], lp, n_classes), _macro_f1(y[te], bp, n_classes)
        learned_f1.append(lf); base_f1.append(bf)
        print(f"[train_gate]   holdout group {g:>6}: learned macroF1={lf:.3f}  "
              f"analytic baseline={bf:.3f}  (n_test={int(te.sum())})")
    if learned_f1:
        print(f"[train_gate] LOGO mean macroF1: learned={np.mean(learned_f1):.3f}  "
              f"analytic={np.mean(base_f1):.3f}")

    # final gate fit on ALL data -> checkpoint
    import torch
    gate = _fit_gate(F, S, y, cfg)
    out = Path(cfg["fusion"]["gate_checkpoint"])
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": gate.net.state_dict(),
                "n_features": F.shape[1], "n_experts": S.shape[1],
                "reliability_features": cfg["fusion"]["reliability_features"],
                "experts": cfg["fusion"]["experts"], "classes": classes},
               out)
    print(f"[train_gate] saved gate -> {out}  (set config fusion.gate: learned to use it)")


if __name__ == "__main__":
    main()
