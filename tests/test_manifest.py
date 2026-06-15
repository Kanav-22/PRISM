"""
tests/test_manifest.py - manifest registration (SQLite + CSV mirror).
Run from repo root:  python -m unittest tests.test_manifest
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from ingestion.manifest import (MANIFEST_COLUMNS, read_manifest,
                                rebuild_manifest_csv, register_recording,
                                rpm_from_filename)
from storage.store import SQLiteStore


def _tiny_oros(path: Path, n: int = 2000, fs: float = 51200.0) -> None:
    """Write a minimal but valid OROS .txt (latin-1, squared char, trailing tab,
    deliberately overstated Number_of_points)."""
    data = np.random.default_rng(0).standard_normal((n, 5))
    with open(path, "w", encoding="latin-1", errors="replace") as f:
        f.write("BEGIN_HEADER\nEND_HEADER\nBEGIN_INFO\n")
        f.write(f"Sampling_frequency\t{fs:.5e}\n")
        f.write("Number_of_tracks\t5 \n")
        f.write(f"Number_of_points\t{n * 10} \n")          # overstated on purpose
        f.write("Name\tacc\tvel\tdis1\tdis2\tExt. sync. 2\t\n")
        f.write("Unit\tm/s\xb2\tm/s\tm\tm\tV\t\n")
        f.write("END_INFO\nBEGIN_DATA\n")
        np.savetxt(f, data, fmt="%.5e", delimiter="\t", newline="\t\n")
        f.write("END_DATA\n")


class TestManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.oros = self.tmp / "rec.txt"
        _tiny_oros(self.oros, n=2000, fs=51200.0)
        self.store = SQLiteStore(":memory:")
        self.csv = self.tmp / "manifest.csv"

    def tearDown(self):
        self.store.close()

    def test_register_trusts_actual_rows(self):
        row = register_recording(
            self.oros, health_state="inner_race", speed_rpm=2002, load="L1",
            replicate=1, store=self.store, write_csv=False,  # no repo side-effects
        )
        # source_fs / n_samples come from the FILE, not the overstated header
        self.assertEqual(row["n_samples"], 2000)
        self.assertAlmostEqual(row["source_fs"], 51200.0, delta=1.0)
        self.assertEqual(row["health_state"], "inner_race")
        # landed in SQLite
        stored = self.store.get_recording(row["recording_id"])
        self.assertEqual(stored["health_state"], "inner_race")
        self.assertEqual(stored["bearing_geometry"]["Nb"], 8)  # geometry snapshot

    def test_csv_mirror(self):
        # point the module's CSV at our temp path by writing directly
        from ingestion import manifest as mod
        row = register_recording(self.oros, health_state="normal", speed_rpm=2002,
                                 store=self.store, write_csv=False)
        mod._append_row(row, self.csv)
        rows = read_manifest(self.csv)
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]), set(MANIFEST_COLUMNS))
        self.assertEqual(rows[0]["health_state"], "normal")
        self.assertEqual(int(rows[0]["n_samples"]), 2000)

    def test_rebuild_from_store(self):
        register_recording(self.oros, health_state="outer_race", store=self.store,
                           write_csv=False)
        register_recording(self.oros, health_state="ball_fault", store=self.store,
                           write_csv=False)
        n = rebuild_manifest_csv(store=self.store, csv_path=self.csv)
        self.assertEqual(n, 2)
        states = {r["health_state"] for r in read_manifest(self.csv)}
        self.assertEqual(states, {"outer_race", "ball_fault"})


class TestRpmFromFilename(unittest.TestCase):
    """Bug 3.1 fix: filename rpm parsing - never guess, never default."""

    def test_campaign_names(self):
        self.assertEqual(rpm_from_filename("healthy_300r_noload1.txt"), 300.0)
        self.assertEqual(rpm_from_filename("defective_1200r_load1.txt"), 1200.0)
        self.assertEqual(rpm_from_filename("healthy_3000r_load2.txt"), 3000.0)
        self.assertEqual(rpm_from_filename("defective_300rpm_noload_freq.txt"), 300.0)
        self.assertEqual(
            rpm_from_filename("20260605_142731_2002rpm_Measurement6.txt"), 2002.0)

    def test_case_insensitive_and_path(self):
        self.assertEqual(rpm_from_filename("HEALTHY_1500RPM_L1.TXT"), 1500.0)
        self.assertEqual(
            rpm_from_filename(Path("data/zht1_raw/x/healthy_900r.txt")), 900.0)

    def test_no_rpm_returns_none(self):
        self.assertIsNone(rpm_from_filename("synth.txt"))
        self.assertIsNone(rpm_from_filename("Measurement6.txt"))
        # digits NOT in the rpm position must not match
        self.assertIsNone(rpm_from_filename("rec_20260605.txt"))      # date
        self.assertIsNone(rpm_from_filename("healthy_12r_load1.txt"))  # 2 digits
        self.assertIsNone(rpm_from_filename("healthy_12345r_l1.txt"))  # 5 digits


if __name__ == "__main__":
    unittest.main(verbosity=2)
