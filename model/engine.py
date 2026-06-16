"""
engine.py - device, training loop, and evaluation (shared by pretrain / transfer /
benchmark). Honest metrics only: accuracy + macro-F1 + confusion on the held-out
(cross-condition) set; model selection on val macro-F1 with early stopping.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from config import load_config
from model.heads import multitask_loss


def get_device(cfg: dict | None = None) -> str:
    d = (cfg or load_config())["model"]["train"].get("device", "auto")
    if d == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return d


@torch.no_grad()
def evaluate(model, loader, *, normal_index: int, num_classes: int, device: str,
             cfg: dict | None = None) -> dict:
    model.eval()
    ys, ps, tot, n = [], [], 0.0, 0
    for x, y in loader:
        x, y = x.to(device), y.to(device)
        out = model(x)
        loss, _ = multitask_loss(out, y, normal_index=normal_index, cfg=cfg)
        tot += float(loss) * len(y); n += len(y)
        ys.append(y.cpu().numpy())
        ps.append(out["class_logits"].argmax(1).cpu().numpy())
    if n == 0:
        return {"loss": 0.0, "accuracy": 0.0, "macro_f1": 0.0, "confusion": [], "n": 0}
    y = np.concatenate(ys); p = np.concatenate(ps)
    labels = list(range(num_classes))
    # macro-F1 averages over classes PRESENT in the ground truth only --
    # averaging over absent classes (F1=0 by definition) made a perfect
    # 2-class ZHT1 result read as 0.5. Confusion stays full-size.
    present = sorted(set(int(v) for v in y))
    return {
        "loss": tot / n,
        "accuracy": float(accuracy_score(y, p)),
        "macro_f1": float(f1_score(y, p, average="macro", labels=present, zero_division=0)),
        "confusion": confusion_matrix(y, p, labels=labels).tolist(),
        "n": n,
    }


def train_model(model, train_loader, val_loader, *, cfg: dict | None = None,
                epochs: int, lr: float, weight_decay: float = 0.0,
                normal_index: int, num_classes: int, device: str | None = None,
                patience: int = 7, verbose: bool = True):
    """Train with Adam + early stopping on val macro-F1. Returns (best_state,
    history, best_metrics); model is left holding the best weights."""
    cfg = cfg or load_config()
    device = device or get_device(cfg)
    model.to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)

    best = {"macro_f1": -1.0}
    best_state = None
    bad = 0
    history = []
    for ep in range(1, epochs + 1):
        model.train()
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            out = model(x)
            loss, _ = multitask_loss(out, y, normal_index=normal_index, cfg=cfg)
            loss.backward()
            opt.step()
        val = evaluate(model, val_loader, normal_index=normal_index,
                       num_classes=num_classes, device=device, cfg=cfg)
        history.append(val)
        improved = val["macro_f1"] > best["macro_f1"]
        if improved:
            best = val
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            bad = 0
        else:
            bad += 1
        if verbose:
            print(f"[train] epoch {ep:3d}  val_acc={val['accuracy']:.3f} "
                  f"macro_f1={val['macro_f1']:.3f} loss={val['loss']:.4f}"
                  f"{'  *' if improved else ''}")
        if bad >= patience:
            if verbose:
                print(f"[train] early stop at epoch {ep} (no val gain for {patience})")
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    return best_state, history, best
