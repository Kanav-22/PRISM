"""
test_fusion.py - unit tests for the reliability-gated fusion (intelligence/fusion.py).

Constructs ExpertResults directly (no signals) for deterministic checks of the gate,
the weighting, dissent surfacing, and the GOVERNANCE rule that physics is co-equal
(no veto). Uses stdlib unittest only. ASCII-only.
"""
import unittest

import numpy as np

from config import load_config
from intelligence.experts import ExpertResult, fusion_classes
from intelligence.fusion import (analytic_gate, fuse, reliability_features)


def _result(name, scores, reliability):
    s = np.asarray(scores, dtype=float)
    i = int(np.argmax(s))
    classes = fusion_classes(load_config())
    return ExpertResult(name, True, s, classes[i], float(s[i]), reliability)


def _unavailable(name):
    classes = fusion_classes(load_config())
    n = len(classes)
    return ExpertResult(name, False, np.full(n, 1.0 / n), "unknown", 0.0, {})


class TestReliabilityFeatures(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def _results(self):
        return {
            "physics": _result("physics", [0.9, 0.0, 0.1, 0.0], {"shaft_conf": 0.8}),
            "model": _result("model", [0.8, 0.0, 0.2, 0.0],
                             {"model_anomaly": 0.1, "model_entropy": 0.2}),
            "dsp": _result("dsp", [0.7, 0.0, 0.3, 0.0], {"sk_peak_norm": 2.0}),
        }

    def test_vector_length_matches_config_order(self):
        f = reliability_features(self._results(), rpm=1500.0, cfg=self.cfg)
        self.assertEqual(len(f), len(self.cfg["fusion"]["reliability_features"]))

    def test_features_are_finite_and_bounded(self):
        f = reliability_features(self._results(), rpm=1500.0, cfg=self.cfg)
        self.assertTrue(np.all(np.isfinite(f)))
        self.assertTrue(np.all(f >= 0.0) and np.all(f <= 1.0))


class TestAnalyticGate(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_weights_sum_to_one(self):
        res = {
            "physics": _result("physics", [0.9, 0, 0.1, 0], {"shaft_conf": 0.9}),
            "model": _result("model", [0.8, 0, 0.2, 0], {"model_entropy": 0.1}),
            "dsp": _result("dsp", [0.6, 0, 0.4, 0], {"sk_peak_norm": 1.5}),
        }
        w = analytic_gate(res, self.cfg)
        self.assertAlmostEqual(sum(w.values()), 1.0, places=6)
        self.assertTrue(all(v >= 0.0 for v in w.values()))

    def test_unavailable_expert_gets_zero_weight(self):
        res = {
            "physics": _result("physics", [0.9, 0, 0.1, 0], {"shaft_conf": 0.9}),
            "model": _unavailable("model"),
            "dsp": _result("dsp", [0.6, 0, 0.4, 0], {"sk_peak_norm": 1.5}),
        }
        w = analytic_gate(res, self.cfg)
        self.assertEqual(w["model"], 0.0)
        self.assertAlmostEqual(w["physics"] + w["dsp"], 1.0, places=6)


class TestFuse(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.classes = fusion_classes(self.cfg)

    def test_all_agree_no_dissent(self):
        res = {
            "physics": _result("physics", [0.1, 0, 0.9, 0], {"shaft_conf": 0.9}),
            "model": _result("model", [0.2, 0, 0.8, 0], {"model_entropy": 0.1}),
            "dsp": _result("dsp", [0.3, 0, 0.7, 0], {"sk_peak_norm": 2.0}),
        }
        out = fuse(res, rpm=1500.0, cfg=self.cfg)
        self.assertEqual(out["verdict"], "outer_race")
        self.assertEqual(out["dissent"], [])
        self.assertAlmostEqual(sum(out["weights"].values()), 1.0, places=5)

    def test_dissent_is_surfaced(self):
        res = {
            "physics": _result("physics", [0.1, 0, 0.9, 0], {"shaft_conf": 0.9}),
            "model": _result("model", [0.1, 0, 0.9, 0], {"model_entropy": 0.1}),
            "dsp": _result("dsp", [0.1, 0, 0.1, 0.8], {"sk_peak_norm": 2.0}),
        }
        out = fuse(res, rpm=1500.0, cfg=self.cfg)
        self.assertEqual(out["verdict"], "outer_race")
        names = [d["expert"] for d in out["dissent"]]
        self.assertIn("dsp", names)

    def test_physics_has_no_veto(self):
        """GOVERNANCE: physics is co-equal. If model+dsp confidently outweigh a
        weakly-confident physics call, the fused verdict follows the majority and
        physics dissent is surfaced (not silently overridden into agreement)."""
        res = {
            # physics weakly says inner_race, with LOW shaft_conf -> low weight
            "physics": _result("physics", [0.45, 0.55, 0.0, 0.0], {"shaft_conf": 0.05}),
            # model + dsp strongly say outer_race, high reliability -> high weight
            "model": _result("model", [0.05, 0.0, 0.95, 0.0], {"model_entropy": 0.02}),
            "dsp": _result("dsp", [0.1, 0.0, 0.9, 0.0], {"sk_peak_norm": 5.0}),
        }
        out = fuse(res, rpm=1500.0, cfg=self.cfg)
        self.assertEqual(out["verdict"], "outer_race")          # physics did NOT veto
        self.assertIn("physics", [d["expert"] for d in out["dissent"]])  # but surfaced

    def test_output_contract(self):
        res = {
            "physics": _result("physics", [0.9, 0, 0.1, 0], {"shaft_conf": 0.9}),
            "model": _result("model", [0.8, 0, 0.2, 0], {"model_entropy": 0.1}),
            "dsp": _result("dsp", [0.7, 0, 0.3, 0], {"sk_peak_norm": 1.0}),
        }
        out = fuse(res, rpm=1500.0, cfg=self.cfg)
        for key in ("verdict", "confidence", "classes", "scores", "weights",
                    "method", "experts", "dissent", "reliability_features"):
            self.assertIn(key, out)
        self.assertEqual(out["method"], "analytic")
        self.assertAlmostEqual(sum(out["scores"].values()), 1.0, places=4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
