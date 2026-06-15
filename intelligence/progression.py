"""
progression.py - ProgressionTracker (carried from V1).

Tracks per-class confidence over time and reports whether a fault is developing
(monotonically rising confidence) - the trend signal for the dashboard.

ASCII-only console output.
"""
from __future__ import annotations

from datetime import datetime, timezone

from config import load_config


class ProgressionTracker:
    def __init__(self, history_length: int | None = None, *, cfg: dict | None = None):
        cfg = cfg or load_config()
        self.history_length = int(
            history_length if history_length is not None
            else cfg.get("intelligence", {}).get("progression_history", 20))
        self.history: list[tuple[str, int, float]] = []  # (iso_ts, class_idx, conf)

    def add(self, class_idx: int, confidence: float) -> None:
        self.history.append((datetime.now(timezone.utc).isoformat(),
                             int(class_idx), float(confidence)))
        if len(self.history) > self.history_length:
            self.history.pop(0)

    def _series(self, class_idx: int) -> list[float]:
        return [c for _, cls, c in self.history if cls == class_idx]

    def is_progressing(self, class_idx: int) -> bool:
        s = self._series(class_idx)
        if len(s) < 5:
            return False
        last5 = s[-5:]
        return all(last5[i] < last5[i + 1] for i in range(4))

    def get_trend(self, class_idx: int) -> str:
        s = self._series(class_idx)
        if len(s) < 3:
            return "INSUFFICIENT_DATA"
        a, b, c = s[-3:]
        if a < b < c:
            return "INCREASING"
        if a > b > c:
            return "DECREASING"
        return "STABLE"

    def get_summary(self) -> dict:
        classes = {cls for _, cls, _ in self.history}
        return {cls: {"trend": self.get_trend(cls),
                      "is_progressing": self.is_progressing(cls)} for cls in classes}
