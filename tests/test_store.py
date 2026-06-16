"""
tests/test_store.py - Store seam: full-report persistence, blob exclusion, and
the idempotent report_json migration (dashboard revamp Phase A).
Run: python -m unittest tests.test_store
"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from storage.store import SQLiteStore


class TestReportPersistence(unittest.TestCase):
    def setUp(self):
        self.s = SQLiteStore(":memory:")

    def tearDown(self):
        self.s.close()

    def test_report_round_trip(self):
        rep = {"verdict": "healthy", "health_index": 92.0,
               "charts": {"spectrum": {"freqs_hz": [1.0, 2.0], "amp": [0.1, 0.2]}}}
        did = self.s.add_diagnosis(verdict="healthy", report=rep)
        self.assertEqual(self.s.get_diagnosis_report(did), rep)

    def test_no_report_returns_none(self):
        did = self.s.add_diagnosis(verdict="healthy")
        self.assertIsNone(self.s.get_diagnosis_report(did))

    def test_missing_id_returns_none(self):
        self.assertIsNone(self.s.get_diagnosis_report(424242))

    def test_blob_excluded_from_summaries(self):
        """report_json must never ride along in get/list/latest - the blob is
        only fetched explicitly by id (keeps history lists + WS 'latest' lean)."""
        did = self.s.add_diagnosis(verdict="healthy", report={"big": "blob"})
        for label, row in (("get", self.s.get_diagnosis(did)),
                           ("latest", self.s.latest_diagnosis()),
                           ("list", self.s.list_diagnoses()[0])):
            self.assertIsNotNone(row, label)
            self.assertNotIn("report_json", row, label)
            self.assertEqual(row["id"], did, label)


_OLD_SCHEMA = """
CREATE TABLE diagnoses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recording_id INTEGER, source TEXT NOT NULL, verdict TEXT,
    health_index REAL, severity TEXT, shaft_rpm REAL, iso_zone TEXT,
    model_class TEXT, model_confidence REAL, matched_peaks TEXT,
    notes TEXT DEFAULT '', created_at TEXT NOT NULL);
INSERT INTO diagnoses (source, verdict, created_at)
    VALUES ('physics', 'healthy', '2026-01-01T00:00:00+00:00');
"""


class TestMigration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_pre_revamp_db_gains_report_column(self):
        """A DB created before the revamp (no report_json column) must be
        migrated in place on open, keeping its rows readable."""
        db = self.tmpdir / "old.db"
        conn = sqlite3.connect(str(db))
        conn.executescript(_OLD_SCHEMA)
        conn.commit()
        conn.close()

        s = SQLiteStore(db)   # idempotent ALTER TABLE runs here
        try:
            cols = {r[1] for r in s.conn.execute("PRAGMA table_info(diagnoses)")}
            self.assertIn("report_json", cols)
            # legacy row: readable, no blob
            self.assertEqual(s.get_diagnosis(1)["verdict"], "healthy")
            self.assertIsNone(s.get_diagnosis_report(1))
            # new rows persist reports normally after migration
            did = s.add_diagnosis(verdict="watch", report={"k": "v"})
            self.assertEqual(s.get_diagnosis_report(did), {"k": "v"})
        finally:
            s.close()

    def test_migration_idempotent(self):
        db = self.tmpdir / "fresh.db"
        SQLiteStore(db).close()
        s = SQLiteStore(db)   # second open: column already there, no error
        try:
            cols = {r[1] for r in s.conn.execute("PRAGMA table_info(diagnoses)")}
            self.assertIn("report_json", cols)
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
