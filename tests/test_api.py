"""
tests/test_api.py - FastAPI endpoints via TestClient (no server, in-memory store).
Uses a small synthetic OROS file so it runs fast. Run: python -m unittest tests.test_api
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from api.main import app
from storage.store import SQLiteStore


def _synth_oros(path: Path, n=76800, fs=51200.0):
    rng = np.random.default_rng(0)
    t = np.arange(n) / fs
    acc = 0.05 * np.sin(2 * np.pi * 33.4 * t) + 0.02 * rng.standard_normal(n)
    vel = 0.002 * np.sin(2 * np.pi * 33.4 * t)
    dis1 = 5e-6 * rng.standard_normal(n)
    dis2 = 5e-6 * rng.standard_normal(n)
    sync = -np.ones(n)
    data = np.column_stack([acc, vel, dis1, dis2, sync])
    with open(path, "w", encoding="latin-1", errors="replace") as f:
        f.write("BEGIN_HEADER\nEND_HEADER\nBEGIN_INFO\n")
        f.write(f"Sampling_frequency\t{fs:.5e}\n")
        f.write("Number_of_tracks\t5 \n")
        f.write(f"Number_of_points\t{n * 10} \n")
        f.write("Name\tacc\tvel\tdis1\tdis2\tExt. sync. 2\t\n")
        f.write("Unit\tm/s\xb2\tm/s\tm\tm\tV\t\n")
        f.write("END_INFO\nBEGIN_DATA\n")
        np.savetxt(f, data, fmt="%.5e", delimiter="\t", newline="\t\n")
        f.write("END_DATA\n")


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # keep unit tests OFFLINE/deterministic: hide any real key so the advisor
        # uses the template backend instead of calling Groq.
        import os
        cls._saved_key = os.environ.pop("GROQ_API_KEY", None)
        app.state.store = SQLiteStore(":memory:")     # isolate from the repo db
        cls.client = TestClient(app)
        cls.tmp = Path(tempfile.mkdtemp()) / "synth.txt"
        _synth_oros(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        import os
        if cls._saved_key is not None:
            os.environ["GROQ_API_KEY"] = cls._saved_key   # restore for other code
        app.state.store.close()
        app.state.store = None
        # clean up the file the upload test saved into the watched folder
        from config import resolve_path
        inc = resolve_path("paths.incoming_dir")
        for p in (inc / "drop.txt", inc / "drop.txt.processed"):
            try:
                p.unlink()
            except OSError:
                pass

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_diagnose_and_history(self):
        # filename carries the rpm (Bug 3.1 fix: no silent config default)
        with open(self.tmp, "rb") as f:
            r = self.client.post("/diagnose",
                                 files={"file": ("synth_1500rpm.txt", f, "text/plain")})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("diagnosis", body)
        self.assertIn(body["diagnosis"]["verdict"], ["healthy", "inner_race",
                                                     "outer_race", "ball_fault"])
        self.assertIn("advice", body)
        self.assertTrue(len(body["advice"]["citations"]) >= 1)
        # history now has it
        latest = self.client.get("/diagnoses/latest").json()
        self.assertIn("verdict", latest)

    def test_diagnose_refused_without_rpm(self):
        """Bug 3.1 fix: no manual_rpm and no rpm in the filename -> 400."""
        with open(self.tmp, "rb") as f:
            r = self.client.post("/diagnose",
                                 files={"file": ("synth.txt", f, "text/plain")})
        self.assertEqual(r.status_code, 400)
        self.assertIn("no rpm", r.json()["detail"])

    def test_upload_saves_only(self):
        with open(self.tmp, "rb") as f:
            r = self.client.post("/upload", files={"file": ("drop.txt", f, "text/plain")})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["accepted"])

    def test_websocket_latest(self):
        with self.client.websocket_connect("/ws") as ws:
            msg = ws.receive_json()
            self.assertEqual(msg["event"], "latest")

    # --- dashboard revamp Phase A: report persistence + bench metadata --------

    def test_api_diagnose_persists_full_report(self):
        with open(self.tmp, "rb") as f:
            r = self.client.post("/api/diagnose",
                                 files={"file": ("synth_1500rpm.txt", f, "text/plain")})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        rr = self.client.get(f"/diagnoses/{body['diagnosis_id']}/report")
        self.assertEqual(rr.status_code, 200)
        rb = rr.json()
        self.assertTrue(rb["available"])
        rep = rb["report"]
        self.assertEqual(rep["verdict"], body["verdict"])
        self.assertEqual(rep["recording_id"], body["recording_id"])
        self.assertTrue(len(rep["charts"]["spectrum"]["freqs_hz"]) > 0)
        self.assertIn("fault_lines", rep["charts"]["envelope"])
        # summary rows must NOT carry the blob
        rows = self.client.get("/diagnoses").json()["diagnoses"]
        self.assertNotIn("report_json", rows[0])

    def test_diagnose_endpoint_persists_full_report(self):
        """The watcher-shared path: process_recording now builds report['web'],
        persists it, and the broadcast/drill-down use the same shape."""
        with open(self.tmp, "rb") as f:
            r = self.client.post("/diagnose",
                                 files={"file": ("synth_1500rpm.txt", f, "text/plain")})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("web", body)
        self.assertEqual(body["web"]["verdict"], body["diagnosis"]["verdict"])
        self.assertEqual(body["web"]["diagnosis_id"], body["diagnosis_id"])
        rr = self.client.get(f"/diagnoses/{body['diagnosis_id']}/report").json()
        self.assertTrue(rr["available"])
        self.assertIn("charts", rr["report"])

    def test_report_endpoint_legacy_row(self):
        """Rows written before report persistence: available=false + summary."""
        did = app.state.store.add_diagnosis(source="physics", verdict="healthy",
                                            health_index=90.0, severity="healthy")
        rr = self.client.get(f"/diagnoses/{did}/report")
        self.assertEqual(rr.status_code, 200)
        rb = rr.json()
        self.assertFalse(rb["available"])
        self.assertEqual(rb["summary"]["id"], did)

    def test_report_endpoint_404(self):
        self.assertEqual(self.client.get("/diagnoses/999999/report").status_code, 404)

    def test_bench_meta(self):
        r = self.client.get("/api/bench")
        self.assertEqual(r.status_code, 200)
        b = r.json()
        names = [c["name"] for c in b["channels"]]
        self.assertEqual(names[:4], ["acc", "vel", "dis1", "dis2"])
        self.assertIn("iso", b["routing"])
        self.assertIn("A_B", b["iso_zones"])
        self.assertIn("healthy_min", b["health_thresholds"])
        self.assertIn("estimated", b["bearing"])   # value flips when confirmed
        self.assertTrue(b["rig"])
        self.assertEqual(len(b["classes"]["names"]), len(b["classes"]["display"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
