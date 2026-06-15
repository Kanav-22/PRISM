"""
severity.py - SeverityClassifier (carried from V1).

Maps (class, confidence, progression) -> a severity level + status badge for the
operator view. Confidence thresholds come from config thresholds.severity_confidence.

ASCII-only console output.
"""
from __future__ import annotations

from config import load_config

LEVELS = {
    "NORMAL":     {"color": "green",  "badge": "NORMAL",     "priority": 0},
    "MONITORING": {"color": "yellow", "badge": "MONITORING", "priority": 1},
    "WARNING":    {"color": "orange", "badge": "WARNING",    "priority": 2},
    "CRITICAL":   {"color": "red",    "badge": "CRITICAL",   "priority": 3},
    "UNCERTAIN":  {"color": "gray",   "badge": "UNCERTAIN",  "priority": 0},
}


class SeverityClassifier:
    def __init__(self, thresholds: dict | None = None, *, normal_index: int = 0,
                 cfg: dict | None = None):
        cfg = cfg or load_config()
        self.t = thresholds or cfg["thresholds"]["severity_confidence"]
        self.normal_index = normal_index

    def classify(self, fault_class: int, confidence: float,
                 is_progressing: bool = False, trend: str = "STABLE") -> dict:
        t = self.t
        if fault_class == self.normal_index:
            level, message = "NORMAL", "Normal bearing operation"
        elif confidence < t["uncertain"]:
            level, message = "UNCERTAIN", "Signal inconclusive - insufficient confidence"
        elif confidence >= t["high"] or (is_progressing and confidence >= t["medium"]):
            level = "CRITICAL"
            message = f"Fault confirmed and {'actively developing' if is_progressing else 'severe'}"
        elif confidence >= t["medium"] or is_progressing:
            level = "WARNING"
            message = f"Fault detected{' and progressing' if is_progressing else ''}"
        elif confidence >= t["low"]:
            level, message = "WARNING", "Fault detected - monitor closely"
        else:
            level = "MONITORING"
            message = "Possible early-stage fault - increased monitoring recommended"

        meta = LEVELS[level]
        return {"level": level, "color": meta["color"], "badge": meta["badge"],
                "priority": meta["priority"], "message": message}
