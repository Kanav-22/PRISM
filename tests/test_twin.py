"""
tests/test_twin.py - the digital twin (Phase G): signals, OROS writer, engine,
and the training hard-guard.

Proves the twin produces genuine OROS .txt that the loader reads back correctly,
that each injected condition is RECOVERED by physics.diagnose (the same ground-
truth-independent check the fault-injection demo makes, as a unit test), that the
engine emits + stops cleanly, and that synthetic data is REFUSED by training.

stdlib unittest only; ASCII-only console output.
Run: python -m unittest tests.test_twin
"""
from __future__ import annotations

import copy
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from config import load_config
from ingestion.oros_loader import load_oros
from physics.diagnose import diagnose
from twin.engine import TwinEngine
from twin.signals import CONDITIONS, VERDICT_BY_CONDITION, synth_channels
from twin.writer import write_oros


class TestWriterRoundTrip(unittest.TestCase):
    def test_oros_round_trips_through_loader(self):
        """write_oros -> load_oros: fs trusted from header, sample count from the
        ACTUAL rows (not the intentionally overstated Number_of_points)."""
        fs = 51200.0
        n = 4096
        rng = np.random.default_rng(0)
        chans = {"acc": rng.standard_normal(n), "vel": rng.standard_normal(n),
                 "dis1": rng.standard_normal(n), "dis2": rng.standard_normal(n),
                 "sync": -np.ones(n)}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "twin_normal_2002rpm_001.txt"
            write_oros(p, chans, fs)
            rec = load_oros(p, verbose=False)
            self.assertEqual(rec.fs, fs)
            # actual rows trusted over the header's overstated count (n*10)
            self.assertEqual(rec.channel("acc").shape[0], n)
            self.assertIn("acc", rec.channels())


class TestSignalsRecovered(unittest.TestCase):
    """Each injected condition must be NAMED by the independent physics pipeline."""

    def test_each_condition_recovered_by_diagnose(self):
        cfg = load_config()
        rpm = float(cfg["shaft"]["rpm"])
        fs = float(cfg["source"]["source_fs"])
        with tempfile.TemporaryDirectory() as d:
            for cond in CONDITIONS:
                rng = np.random.default_rng(42)
                chans = synth_channels(cond, rpm, fs, severity="warning",
                                       duration_s=3.0, rng=rng, cfg=cfg)
                p = Path(d) / f"twin_{cond}_{int(rpm)}rpm_001.txt"
                write_oros(p, chans, fs)
                dg = diagnose(p, manual_rpm=rpm)
                self.assertEqual(dg.verdict, VERDICT_BY_CONDITION[cond],
                                 f"{cond}: got verdict '{dg.verdict}'")


class TestLoadAxis(unittest.TestCase):
    """Load scales overall vibration: heavier load -> higher acc + velocity RMS."""

    def test_heavier_load_raises_vibration(self):
        cfg = load_config()
        rpm = float(cfg["shaft"]["rpm"])
        fs = float(cfg["source"]["source_fs"])

        def rms(x):
            return float(np.sqrt(np.mean(np.square(x))))

        prev_acc = prev_vel = -1.0
        for load in ("none", "light", "heavy"):
            ch = synth_channels("outer_race", rpm, fs, severity="warning", load=load,
                                duration_s=1.0, rng=np.random.default_rng(1), cfg=cfg)
            acc_rms, vel_rms = rms(ch["acc"]), rms(ch["vel"])
            self.assertGreater(acc_rms, prev_acc, f"acc not rising at load={load}")
            self.assertGreater(vel_rms, prev_vel, f"vel not rising at load={load}")
            prev_acc, prev_vel = acc_rms, vel_rms

    def test_load_recovered_verdict_unchanged(self):
        # load changes amplitude, not the fault family -> verdict must still hold
        cfg = load_config()
        rpm = float(cfg["shaft"]["rpm"])
        fs = float(cfg["source"]["source_fs"])
        with tempfile.TemporaryDirectory() as d:
            ch = synth_channels("inner_race", rpm, fs, severity="warning", load="heavy",
                                duration_s=3.0, rng=np.random.default_rng(42), cfg=cfg)
            p = Path(d) / f"twin_inner_race_heavy_{int(rpm)}rpm_001.txt"
            write_oros(p, ch, fs)
            self.assertEqual(diagnose(p, manual_rpm=rpm).verdict, "inner_race")


class TestEngine(unittest.TestCase):
    def _cfg(self, root: Path) -> dict:
        cfg = copy.deepcopy(load_config())
        cfg["sources"] = {"active": "twin",
                          "nvgate": {"dir": str(root / "nvgate")},
                          "twin": {"dir": str(root / "twin")}}
        cfg["twin"] = dict(cfg.get("twin", {}))
        cfg["twin"]["duration_seconds"] = 1.0       # keep the test fast
        cfg["twin"]["interval_seconds"] = 3600       # emit once, then idle
        cfg["twin"]["waveform_preview_points"] = 256
        return cfg

    def test_start_emits_then_stop(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            eng = TwinEngine(self._cfg(root))
            try:
                st = eng.start(condition="outer_race", load="heavy")
                self.assertTrue(st["running"])
                self.assertEqual(st["condition"], "outer_race")
                self.assertEqual(st["load"], "heavy")
                # wait for the immediate emit (synth + write of a 1 s recording)
                twin_dir = root / "twin"
                files = []
                for _ in range(100):
                    files = list(twin_dir.glob("*.txt"))
                    if files:
                        break
                    time.sleep(0.1)
                self.assertTrue(files, "engine did not emit a file")
                # rpm still parseable in the filename; load embedded for traceability
                self.assertRegex(files[0].name, r"_\d{3,4}rpm_")
                self.assertIn("heavy", files[0].name)
                from ingestion.manifest import rpm_from_filename
                self.assertEqual(rpm_from_filename(files[0].name), st["rpm"])
            finally:
                st2 = eng.stop()
            self.assertFalse(st2["running"])
            self.assertGreaterEqual(st2["emitted"], 1)
            self.assertTrue(st2["waveform"], "no waveform preview captured")

    def test_unknown_condition_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            eng = TwinEngine(self._cfg(Path(d)))
            with self.assertRaises(ValueError):
                eng.start(condition="not_a_condition")

    def test_unknown_load_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            eng = TwinEngine(self._cfg(Path(d)))
            with self.assertRaises(ValueError):
                eng.start(condition="normal", load="ludicrous")


class TestTrainingHardGuard(unittest.TestCase):
    """Synthetic twin recordings must never enter model training."""

    def test_guard_rejects_twin_sourced_rows(self):
        from model.datamodule import _reject_twin_sources
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            twin_dir = root / "twin"
            twin_dir.mkdir()
            cfg = copy.deepcopy(load_config())
            cfg["sources"] = {"active": "nvgate",
                              "nvgate": {"dir": str(root / "nvgate")},
                              "twin": {"dir": str(twin_dir)}}
            # a real rig row is fine
            ok_rows = [{"oros_file": str(root / "nvgate" / "real_2002rpm.txt"),
                        "health_state": "normal"}]
            _reject_twin_sources(ok_rows, cfg)   # must not raise
            # a twin-sourced row is refused, loudly
            bad_rows = [{"oros_file": str(twin_dir / "twin_outer_race_2002rpm_001.txt"),
                         "health_state": "outer_race"}]
            with self.assertRaises(RuntimeError):
                _reject_twin_sources(bad_rows, cfg)


if __name__ == "__main__":
    unittest.main()
