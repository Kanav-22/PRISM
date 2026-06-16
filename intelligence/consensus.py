"""
consensus.py - ConsensusBuffer (carried from V1; logic was sound).

Holds the last N window predictions and only returns a class when at least
`threshold` fraction agree - otherwise reports uncertain. Smooths per-window
jitter into a stable verdict for the live monitor.

ASCII-only console output.
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from config import load_config


class ConsensusBuffer:
    def __init__(self, window_size: int | None = None, threshold: float | None = None,
                 *, cfg: dict | None = None):
        cfg = cfg or load_config()
        t = cfg["thresholds"]
        self.window_size = int(window_size if window_size is not None else t["consensus_windows"])
        self.threshold = float(threshold if threshold is not None else t["consensus_threshold"])
        self.buffer: list[tuple[int, float]] = []

    def add(self, class_idx: int, confidence: float) -> dict:
        self.buffer.append((int(class_idx), float(confidence)))
        if len(self.buffer) > self.window_size:
            self.buffer.pop(0)

        counts = Counter(c for c, _ in self.buffer)
        total = len(self.buffer)
        best_class, best_count = max(counts.items(), key=lambda x: x[1])
        agreement = best_count / total if total else 0.0

        if agreement >= self.threshold:
            confs = [c for cls, c in self.buffer if cls == best_class]
            return {"consensus_class": best_class, "consensus_name": None,
                    "consensus_confidence": float(np.mean(confs)),
                    "buffer_count": total, "agreement_fraction": agreement}
        return {"consensus_class": None, "consensus_name": None,
                "consensus_confidence": 0.0, "buffer_count": total,
                "agreement_fraction": agreement}

    def reset(self) -> None:
        self.buffer.clear()
