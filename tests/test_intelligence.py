"""
tests/test_intelligence.py - consensus / progression / severity / orchestrator.
Run: python -m unittest tests.test_intelligence
"""
from __future__ import annotations

import unittest

import numpy as np

from intelligence.consensus import ConsensusBuffer
from intelligence.orchestrator import PrismIntelligence
from intelligence.progression import ProgressionTracker
from intelligence.severity import SeverityClassifier


class TestConsensus(unittest.TestCase):
    def test_agreement(self):
        b = ConsensusBuffer(window_size=5, threshold=0.6)
        for _ in range(5):
            r = b.add(2, 0.9)
        self.assertEqual(r["consensus_class"], 2)
        self.assertAlmostEqual(r["agreement_fraction"], 1.0)

    def test_no_consensus(self):
        b = ConsensusBuffer(window_size=4, threshold=0.8)
        b.add(0, 0.5); b.add(1, 0.5); b.add(2, 0.5)
        r = b.add(3, 0.5)
        self.assertIsNone(r["consensus_class"])


class TestProgression(unittest.TestCase):
    def test_increasing(self):
        t = ProgressionTracker(history_length=10)
        for c in (0.1, 0.2, 0.3, 0.4, 0.5):
            t.add(1, c)
        self.assertTrue(t.is_progressing(1))
        self.assertEqual(t.get_trend(1), "INCREASING")

    def test_stable(self):
        t = ProgressionTracker(history_length=10)
        for c in (0.5, 0.5, 0.5):
            t.add(1, c)
        self.assertIn(t.get_trend(1), ("STABLE", "INSUFFICIENT_DATA"))


class TestSeverity(unittest.TestCase):
    def setUp(self):
        self.s = SeverityClassifier(thresholds={"uncertain": 0.7, "low": 0.8,
                                                "medium": 0.9, "high": 0.95},
                                    normal_index=0)

    def test_normal(self):
        self.assertEqual(self.s.classify(0, 0.99)["level"], "NORMAL")

    def test_critical(self):
        self.assertEqual(self.s.classify(2, 0.97)["level"], "CRITICAL")

    def test_uncertain(self):
        self.assertEqual(self.s.classify(2, 0.5)["level"], "UNCERTAIN")


class TestOrchestrator(unittest.TestCase):
    def test_process_stream(self):
        intel = PrismIntelligence()
        out = None
        for _ in range(6):
            out = intel.process(np.array([0.01, 0.01, 0.97, 0.01]))  # class 2, >0.95 high
        self.assertEqual(out["raw_class"], 2)
        self.assertIn("severity", out)
        self.assertEqual(out["consensus_class"], 2)
        self.assertEqual(out["severity"]["level"], "CRITICAL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
