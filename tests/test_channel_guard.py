"""
tests/test_channel_guard.py -- Unit tests for the Bug 4.8 channel guard in
physics/diagnose.py (_verify_channels).

Run from repo root:
    python -m unittest tests.test_channel_guard

Coverage:
  1. A file with the expected names/units passes (incl. the latin-1 squared
     char in 'm/s^2', which must normalize to the config ASCII spelling).
  2. A renamed channel (e.g. 'Input 1' instead of 'acc') fails loudly, and the
     error message carries the ACTUAL header names.
  3. A wrong unit (e.g. acc in 'g') fails loudly with the actual unit.
  4. Channels routed 'ignore' (the sync column, named 'Ext. sync. 2' in real
     exports, 'sync' in config) are NOT checked.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from config import load_config
from ingestion.oros_loader import load_oros
from physics.diagnose import _verify_channels


def _synth_oros(path: Path, names: list[str], units: list[str],
                n: int = 512, fs: float = 51200.0) -> None:
    """Minimal valid OROS .txt with caller-chosen Name/Unit lines."""
    data = np.random.default_rng(0).standard_normal((n, len(names)))
    with open(path, "w", encoding="latin-1", errors="replace") as f:
        f.write("BEGIN_HEADER\nEND_HEADER\nBEGIN_INFO\n")
        f.write(f"Sampling_frequency\t{fs:.5e}\n")
        f.write(f"Number_of_tracks\t{len(names)} \n")
        f.write(f"Number_of_points\t{n} \n")
        f.write("Name\t" + "\t".join(names) + "\t\n")
        f.write("Unit\t" + "\t".join(units) + "\t\n")
        f.write("END_INFO\nBEGIN_DATA\n")
        np.savetxt(f, data, fmt="%.5e", delimiter="\t", newline="\t\n")
        f.write("END_DATA\n")


GOOD_NAMES = ["acc", "vel", "dis1", "dis2", "Ext. sync. 2"]
GOOD_UNITS = ["m/s\xb2", "m/s", "m", "m", "V"]   # 0xB2 = squared char, as OROS writes


class TestChannelGuard(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.tmp = Path(tempfile.mkdtemp())

    def _load(self, names, units):
        p = self.tmp / "rec.txt"
        _synth_oros(p, names, units)
        return load_oros(p, verbose=False)

    def test_expected_header_passes(self):
        rec = self._load(GOOD_NAMES, GOOD_UNITS)
        _verify_channels(rec, self.cfg)   # must not raise

    def test_renamed_channel_fails_with_actual_names(self):
        names = ["Input 1", "vel", "dis1", "dis2", "Ext. sync. 2"]
        rec = self._load(names, GOOD_UNITS)
        with self.assertRaises(ValueError) as ctx:
            _verify_channels(rec, self.cfg)
        msg = str(ctx.exception)
        self.assertIn("channel 'acc' missing", msg)
        self.assertIn("Input 1", msg)    # actual header names are in the error

    def test_wrong_unit_fails_with_actual_unit(self):
        units = ["g", "m/s", "m", "m", "V"]   # acc exported in g, not m/s^2
        rec = self._load(GOOD_NAMES, units)
        with self.assertRaises(ValueError) as ctx:
            _verify_channels(rec, self.cfg)
        msg = str(ctx.exception)
        self.assertIn("unit mismatch", msg)
        self.assertIn("'g'", msg)
        self.assertIn("m/s^2", msg)      # config expectation, ascii-safe

    def test_ignored_sync_channel_not_checked(self):
        """The sync column's name/unit never match config ('sync'/'V' vs the
        real export's 'Ext. sync. 2') - routed 'ignore', so no failure."""
        units = ["m/s\xb2", "m/s", "m", "m", "banana"]
        rec = self._load(GOOD_NAMES, units)
        _verify_channels(rec, self.cfg)   # must not raise

    def test_missing_orbit_channel_fails(self):
        """A 3-column export (no eddy probes) must fail loudly WHILE routing
        still declares dis1/dis2 - removing them from routing is a deliberate
        config decision, not a silent skip. (The shipped default is acc-only as
        of 2026-06-18, so this test sets the orbit routing explicitly to exercise
        the guard mechanism rather than the current default.)"""
        import copy
        cfg = copy.deepcopy(self.cfg)
        cfg["routing"]["physics"] = ["dis1", "dis2"]
        rec = self._load(["acc", "vel", "Ext. sync. 2"], ["m/s\xb2", "m/s", "V"])
        with self.assertRaises(ValueError) as ctx:
            _verify_channels(rec, cfg)
        self.assertIn("dis1", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
