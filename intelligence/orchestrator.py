"""
orchestrator.py - PrismIntelligence: consensus + progression + severity in one
entry point for the API/live monitor (carried from V1, config-driven).

ASCII-only console output.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from config import load_config
from intelligence.consensus import ConsensusBuffer
from intelligence.progression import ProgressionTracker
from intelligence.severity import SeverityClassifier


class PrismIntelligence:
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or load_config()
        self.class_names = self.cfg["classes"]["names"]
        normal_index = self.class_names.index("normal") if "normal" in self.class_names else 0
        self.buffer = ConsensusBuffer(cfg=self.cfg)
        self.tracker = ProgressionTracker(cfg=self.cfg)
        self.severity = SeverityClassifier(normal_index=normal_index, cfg=self.cfg)

    def process(self, probs) -> dict:
        """probs: per-class probability vector (already softmaxed)."""
        probs = np.asarray(probs, dtype=float).ravel()
        raw_class = int(probs.argmax())
        raw_conf = float(probs[raw_class])

        cons = self.buffer.add(raw_class, raw_conf)
        if cons["consensus_class"] is not None:
            cons["consensus_name"] = self.class_names[cons["consensus_class"]]

        self.tracker.add(raw_class, raw_conf)
        is_prog = self.tracker.is_progressing(raw_class)
        trend = self.tracker.get_trend(raw_class)

        eff_class = cons["consensus_class"] if cons["consensus_class"] is not None else raw_class
        eff_conf = cons["consensus_confidence"] if cons["consensus_class"] is not None else raw_conf
        severity = self.severity.classify(eff_class, eff_conf, is_prog, trend)

        return {
            "raw_class": raw_class, "raw_class_name": self.class_names[raw_class],
            "raw_confidence": raw_conf,
            "consensus_class": cons["consensus_class"],
            "consensus_name": cons["consensus_name"],
            "consensus_confidence": cons["consensus_confidence"],
            "agreement_fraction": cons["agreement_fraction"],
            "severity": severity,
            "progression": {"trend": trend, "is_progressing": is_prog,
                            "summary": self.tracker.get_summary()},
            "is_uncertain": cons["consensus_class"] is None,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    @staticmethod
    def softmax(logits) -> np.ndarray:
        e = np.exp(np.asarray(logits, float) - np.max(logits))
        return e / e.sum()
