"""
tests/test_source_toggle.py - runtime input-source selector (rig vs digital twin).

Covers api.source_state (the hard switch + baseline-marking) and the
/api/source + /health API surface. Uses an isolated temp config so the repo's
real data/active_source.txt and watched folders are never touched.
stdlib unittest only; ASCII-only console output.

Run: python -m unittest tests.test_source_toggle
"""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import api.source_state as ss
from api.main import app
from api.watcher import _mark_path, process_incoming_once
from config import load_config
from storage.store import SQLiteStore


def _cfg(root: Path) -> dict:
    """The real config with sources + paths redirected into a temp dir, so the
    full pipeline (routing, geometry, ...) works while staying isolated. Absolute
    temp dirs mean resolve_path returns them verbatim (no repo-root anchoring)."""
    cfg = copy.deepcopy(load_config())
    cfg["paths"]["incoming_dir"] = str(root / "nvgate")
    cfg["paths"]["active_source_file"] = str(root / "active_source.txt")
    cfg["sources"] = {
        "active": "nvgate",
        "nvgate": {"dir": str(root / "nvgate")},
        "twin": {"dir": str(root / "twin")},
    }
    return cfg


class TestSourceState(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = _cfg(self.root)
        ss.reset()

    def tearDown(self):
        ss.reset()
        self._tmp.cleanup()

    def test_available_sources(self):
        self.assertEqual(set(ss.available_sources(self.cfg)), {"nvgate", "twin"})

    def test_default_active_is_config_default(self):
        self.assertEqual(ss.active_source(self.cfg), "nvgate")
        self.assertEqual(ss.active_incoming_dir(self.cfg), self.root / "nvgate")

    def test_switch_changes_active_dir_and_persists(self):
        ss.set_active_source("twin", self.cfg)
        self.assertEqual(ss.active_source(self.cfg), "twin")
        self.assertEqual(ss.active_incoming_dir(self.cfg), self.root / "twin")
        # persisted -> a fresh resolution (cache cleared) reads it back
        ss.reset()
        self.assertEqual(ss.active_source(self.cfg), "twin")

    def test_unknown_source_raises(self):
        with self.assertRaises(ValueError):
            ss.set_active_source("ghost", self.cfg)

    def test_switch_baseline_marks_existing_files(self):
        twin = self.root / "twin"
        twin.mkdir(parents=True)
        old = twin / "old_1500rpm.txt"
        old.write_text("stale", encoding="utf-8")
        ss.set_active_source("twin", self.cfg)
        # the pre-existing file is marked processed -> won't be replayed
        self.assertTrue(_mark_path(old).exists())

    def test_unknown_block_falls_back_to_incoming_dir(self):
        cfg = {"paths": {"incoming_dir": str(self.root / "only")}}
        self.assertEqual(ss.available_sources(cfg), ["nvgate"])
        self.assertEqual(ss.source_dir("nvgate", cfg), self.root / "only")


class TestProcessIncomingActiveDir(unittest.TestCase):
    """process_incoming_once consumes the active source's folder by default."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = _cfg(self.root)
        ss.reset()
        self.store = SQLiteStore(":memory:")

    def tearDown(self):
        self.store.close()
        ss.reset()
        self._tmp.cleanup()

    def _drop(self, where: str, name: str) -> Path:
        # reuse the synthetic OROS writer from the API tests
        from tests.test_api import _synth_oros
        d = self.root / where
        d.mkdir(parents=True, exist_ok=True)
        f = d / name
        _synth_oros(f)
        return f

    def test_active_twin_processes_twin_only(self):
        self._drop("nvgate", "rig_1500rpm.txt")
        self._drop("twin", "twin_1500rpm.txt")
        ss.set_active_source("twin", self.cfg, baseline_mark=False)
        reps = process_incoming_once(cfg=self.cfg, store=self.store, verbose=False)
        files = {r["diagnosis"]["source_file"].split("\\")[-1].split("/")[-1] for r in reps}
        self.assertIn("twin_1500rpm.txt", files)
        self.assertNotIn("rig_1500rpm.txt", files)


class TestSourceAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        cls._saved_key = os.environ.pop("GROQ_API_KEY", None)
        app.state.store = SQLiteStore(":memory:")
        cls.client = TestClient(app)
        ss.reset()

    @classmethod
    def tearDownClass(cls):
        import os
        if cls._saved_key is not None:
            os.environ["GROQ_API_KEY"] = cls._saved_key
        app.state.store.close()
        app.state.store = None
        # restore the real config's default so other tests/servers are unaffected
        ss.set_active_source("nvgate", baseline_mark=False)
        ss.reset()

    def test_get_source_shape(self):
        r = self.client.get("/api/source")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("active", body)
        self.assertIn("twin", body["available"])

    def test_health_reports_active_source(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertIn("active_source", r.json())

    def test_switch_and_back(self):
        r = self.client.post("/api/source", json={"source": "twin"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["active"], "twin")
        self.assertEqual(self.client.get("/api/source").json()["active"], "twin")
        # invalid source -> 400
        self.assertEqual(self.client.post("/api/source",
                                          json={"source": "nope"}).status_code, 400)
        # back to nvgate
        self.assertEqual(self.client.post("/api/source",
                                          json={"source": "nvgate"}).json()["active"],
                         "nvgate")


if __name__ == "__main__":
    unittest.main(verbosity=2)
