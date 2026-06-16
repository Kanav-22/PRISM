"""
test_experts.py - unit tests for the three fusion experts (intelligence/experts.py).

Uses stdlib unittest only (no pytest). Signal-based; the model expert is tolerant
(passes whether or not a checkpoint/torch is available). ASCII-only.
"""
import unittest

import numpy as np

from config import load_config
from intelligence.experts import (DspExpert, ExpertInput, PhysicsExpert,
                                   fusion_classes, run_experts)
from physics import fault_frequencies as ff


def _clean_signal(cfg, rpm=1500.0, secs=1.2, seed=0):
    fs = float(cfg["resample"]["model_fs"])
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * secs)) / fs
    fr = rpm / 60.0
    return 0.5 * np.sin(2 * np.pi * fr * t) + 0.05 * rng.standard_normal(len(t)), fs


def _bpfo_impulsive(cfg, rpm=1500.0, secs=1.2, seed=0):
    """Clean shaft tone + periodic BPFO-rate impacts ringing a 4 kHz resonance."""
    base, fs = _clean_signal(cfg, rpm, secs, seed)
    fr = rpm / 60.0
    geom = ff.BearingGeometry.from_config(cfg)
    bpfo = ff.bpfo(fr, geom)
    n = len(base)
    imp = np.zeros(n)
    period = max(1, int(fs / bpfo))
    for k in range(0, n, period):
        m = min(period, n - k)
        env = np.exp(-np.arange(m) / (fs * 0.001))
        imp[k:k + m] += env * np.sin(2 * np.pi * 4000.0 * np.arange(m) / fs)
    return base + 0.8 * imp, fs


class TestPhysicsExpert(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.classes = fusion_classes(self.cfg)

    def test_scores_are_a_valid_probability_vector(self):
        sig, fs = _clean_signal(self.cfg)
        r = PhysicsExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(len(r.scores), len(self.classes))
        self.assertAlmostEqual(float(np.sum(r.scores)), 1.0, places=5)
        self.assertTrue(np.all(r.scores >= 0.0))
        self.assertIn(r.verdict, self.classes)

    def test_clean_signal_reads_normal(self):
        sig, fs = _clean_signal(self.cfg)
        r = PhysicsExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(r.verdict, "normal")

    def test_reliability_exposes_shaft_conf(self):
        sig, fs = _clean_signal(self.cfg)
        r = PhysicsExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertIn("shaft_conf", r.reliability)
        self.assertGreaterEqual(r.reliability["shaft_conf"], 0.0)
        self.assertLessEqual(r.reliability["shaft_conf"], 1.0)


class TestDspExpert(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.classes = fusion_classes(self.cfg)

    def test_scores_are_a_valid_probability_vector(self):
        sig, fs = _clean_signal(self.cfg)
        r = DspExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(len(r.scores), len(self.classes))
        self.assertAlmostEqual(float(np.sum(r.scores)), 1.0, places=5)

    def test_clean_signal_reads_normal(self):
        sig, fs = _clean_signal(self.cfg)
        r = DspExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(r.verdict, "normal")

    def test_bpfo_impacts_read_outer_race(self):
        sig, fs = _bpfo_impulsive(self.cfg)
        r = DspExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(r.verdict, "outer_race")
        self.assertGreater(r.reliability["sk_peak_norm"], 1.0)  # genuinely impulsive


class TestModelExpert(unittest.TestCase):
    """Tolerant: the served checkpoint may or may not be present."""

    def setUp(self):
        self.cfg = load_config()
        self.classes = fusion_classes(self.cfg)

    def test_result_is_well_formed_either_way(self):
        sig, fs = _clean_signal(self.cfg)
        from intelligence.experts import ModelExpert
        r = ModelExpert().score(ExpertInput(sig, fs, 1500.0, cfg=self.cfg))
        self.assertEqual(len(r.scores), len(self.classes))
        self.assertAlmostEqual(float(np.sum(r.scores)), 1.0, places=5)
        if r.available:
            self.assertIn("model_entropy", r.reliability)


class TestRunExperts(unittest.TestCase):
    def test_runs_all_three(self):
        cfg = load_config()
        sig, fs = _clean_signal(cfg)
        res = run_experts(ExpertInput(sig, fs, 1500.0, cfg=cfg))
        self.assertEqual(set(res.keys()), {"physics", "model", "dsp"})

    def test_as_dict_shape(self):
        cfg = load_config()
        classes = fusion_classes(cfg)
        sig, fs = _clean_signal(cfg)
        r = PhysicsExpert().score(ExpertInput(sig, fs, 1500.0, cfg=cfg))
        d = r.as_dict(classes)
        self.assertEqual(set(d["scores"].keys()), set(classes))
        self.assertIn("verdict", d)
        self.assertIn("reliability", d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
