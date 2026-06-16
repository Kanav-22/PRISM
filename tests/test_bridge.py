"""
test_bridge.py - unit tests for deploy/nvgate_bridge.py.

Uses stdlib unittest only (no pytest required).
ASCII-only console output.
"""
import io
import sys
import tempfile
import unittest
from pathlib import Path

from deploy.nvgate_bridge import _dest_name, _is_stable, scan_once


# ---------------------------------------------------------------------------
# _dest_name
# ---------------------------------------------------------------------------

class TestDestName(unittest.TestCase):
    def test_keeps_name_when_rpm_already_present(self):
        src = Path("healthy_1500rpm_noload1.txt")
        self.assertEqual(_dest_name(src, 1500), "healthy_1500rpm_noload1.txt")

    def test_keeps_name_with_short_r_pattern(self):
        src = Path("meas_300r_run1.txt")
        self.assertEqual(_dest_name(src, 1200), "meas_300r_run1.txt")

    def test_stamps_rpm_when_missing(self):
        result = _dest_name(Path("measurement_20260620.txt"), 1500)
        self.assertEqual(result, "measurement_20260620_1500rpm.txt")

    def test_stamps_different_speeds(self):
        for rpm in [300, 600, 1200, 2000, 3000]:
            result = _dest_name(Path("meas.txt"), rpm)
            self.assertIn(f"_{rpm}rpm", result)

    def test_keeps_extension(self):
        result = _dest_name(Path("data_file.txt"), 1500)
        self.assertTrue(result.endswith(".txt"))


# ---------------------------------------------------------------------------
# scan_once
# ---------------------------------------------------------------------------

class TestScanOnce(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.src_dir = root / "nvgate"
        self.dst_dir = root / "incoming"
        self.src_dir.mkdir()
        self.dst_dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _make(self, name: str, content: bytes = b"x" * 100) -> Path:
        f = self.src_dir / name
        f.write_bytes(content)
        return f

    def test_moves_file_with_rpm_in_name(self):
        self._make("test_1500rpm_run1.txt")
        moved = scan_once(self.src_dir, self.dst_dir, rpm=1500, wait_s=0.0, processed=set())
        self.assertEqual(moved, ["test_1500rpm_run1.txt"])
        self.assertTrue((self.dst_dir / "test_1500rpm_run1.txt").exists())

    def test_stamps_rpm_when_missing(self):
        self._make("measurement_001.txt")
        moved = scan_once(self.src_dir, self.dst_dir, rpm=1200, wait_s=0.0, processed=set())
        self.assertEqual(len(moved), 1)
        self.assertIn("1200rpm", moved[0])
        self.assertTrue((self.dst_dir / moved[0]).exists())

    def test_skips_already_processed(self):
        f = self._make("test_1500rpm.txt")
        moved = scan_once(self.src_dir, self.dst_dir, rpm=1500, wait_s=0.0, processed={f})
        self.assertEqual(moved, [])

    def test_skips_and_warns_when_rpm_zero_and_no_name_rpm(self):
        self._make("no_speed_info.txt")
        processed: set = set()
        buf = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = buf
        try:
            moved = scan_once(self.src_dir, self.dst_dir, rpm=0, wait_s=0.0,
                              processed=processed)
        finally:
            sys.stdout = old_stdout
        self.assertEqual(moved, [])
        self.assertIn("WARNING", buf.getvalue())

    def test_does_not_overwrite_existing_dest(self):
        self._make("test_1500rpm.txt", b"new")
        (self.dst_dir / "test_1500rpm.txt").write_bytes(b"old")
        moved = scan_once(self.src_dir, self.dst_dir, rpm=1500, wait_s=0.0, processed=set())
        self.assertEqual(moved, [])
        self.assertEqual((self.dst_dir / "test_1500rpm.txt").read_bytes(), b"old")

    def test_processes_multiple_files(self):
        for i in range(3):
            self._make(f"meas_{i:03d}_1500rpm.txt")
        moved = scan_once(self.src_dir, self.dst_dir, rpm=1500, wait_s=0.0, processed=set())
        self.assertEqual(len(moved), 3)


# ---------------------------------------------------------------------------
# _is_stable
# ---------------------------------------------------------------------------

class TestIsStable(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_stable_file_returns_true(self):
        f = self.tmp / "stable.txt"
        f.write_bytes(b"x" * 1000)
        self.assertTrue(_is_stable(f, wait_s=0.1, poll=0.05))

    def test_missing_file_returns_false(self):
        f = self.tmp / "ghost.txt"
        self.assertFalse(_is_stable(f, wait_s=0.1, poll=0.05))


if __name__ == "__main__":
    unittest.main(verbosity=2)
