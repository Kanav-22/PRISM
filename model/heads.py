"""
heads.py - the 3 model outputs and the multi-task loss.

Heads (Project Guide section: 'heads.py  3 outputs'):
  class        - bearing-class logits (the primary task; physics-confirmed labels)
  health_index - 0..100 scalar (sigmoid x100); higher = healthier
  anomaly      - logit for normal-vs-fault (healthy-trained anomaly signal)

For pretraining the auxiliary targets are derived from the class label
(normal -> healthy/anomaly 0; any fault -> low health/anomaly 1). When real
severity data exists, the health-index target becomes a continuous severity.

ASCII-only console output.
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F

from config import load_config


class MultiHead(nn.Module):
    def __init__(self, embed_dim: int, num_classes: int):
        super().__init__()
        self.cls = nn.Linear(embed_dim, num_classes)
        self.health = nn.Linear(embed_dim, 1)
        self.anomaly = nn.Linear(embed_dim, 1)

    def forward(self, z: torch.Tensor) -> dict:
        return {
            "class_logits": self.cls(z),
            "health": torch.sigmoid(self.health(z)).squeeze(-1) * 100.0,
            "anomaly": self.anomaly(z).squeeze(-1),
        }


def derive_aux_targets(labels: torch.Tensor, normal_index: int) -> tuple[torch.Tensor, torch.Tensor]:
    """From class labels derive (health_target 0..100, anomaly_target 0/1).

    normal -> health 100, anomaly 0 ; any fault -> health 0, anomaly 1.
    """
    is_fault = (labels != normal_index).float()
    health_target = (1.0 - is_fault) * 100.0
    return health_target, is_fault


def multitask_loss(out: dict, labels: torch.Tensor, *, normal_index: int,
                   weights: dict | None = None, cfg: dict | None = None) -> tuple[torch.Tensor, dict]:
    """Weighted sum of class CE (primary), anomaly BCE, health MSE.

    Returns (total_loss, components dict) for logging.
    """
    cfg = cfg or load_config()
    w = weights or cfg["model"]["loss_weights"]

    health_t, anom_t = derive_aux_targets(labels, normal_index)
    l_cls = F.cross_entropy(out["class_logits"], labels)
    l_anom = F.binary_cross_entropy_with_logits(out["anomaly"], anom_t)
    l_health = F.mse_loss(out["health"] / 100.0, health_t / 100.0)  # scale to [0,1]

    total = (float(w["class"]) * l_cls
             + float(w["anomaly"]) * l_anom
             + float(w["health"]) * l_health)
    return total, {"class": float(l_cls), "anomaly": float(l_anom),
                   "health": float(l_health), "total": float(total)}
