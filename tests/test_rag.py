"""
tests/test_rag.py - fast unit tests for RAG pure functions (no chroma/index).
Run: python -m unittest tests.test_rag
"""
from __future__ import annotations

import types
import unittest

from rag.advisor import build_query, diagnosis_from_physics
from rag.ingest import chunk_text


class TestChunking(unittest.TestCase):
    def test_strips_id_prefix(self):
        chunks = chunk_text("bf_006|hello world\nmaint_01|do the thing",
                            max_chars=200, overlap=10)
        joined = " ".join(chunks)
        self.assertNotIn("bf_006|", joined)
        self.assertNotIn("maint_01|", joined)
        self.assertIn("hello world", joined)

    def test_respects_max_chars(self):
        text = "\n".join(f"line number {i} with some words" for i in range(200))
        chunks = chunk_text(text, max_chars=120, overlap=20)
        self.assertTrue(all(len(c) <= 120 + 1 for c in chunks))
        self.assertTrue(len(chunks) > 1)

    def test_no_empty_chunks(self):
        chunks = chunk_text("\n\n  \n a real line \n\n", max_chars=100, overlap=10)
        self.assertTrue(all(c.strip() for c in chunks))


class TestQuery(unittest.TestCase):
    def test_build_query_fault(self):
        q = build_query({"verdict": "inner_race", "iso_zone": "C",
                         "matched": [{"label": "BPFI x1"}], "severity": "warning"})
        self.assertIn("inner race", q)
        self.assertIn("BPFI x1", q)
        self.assertIn("zone C", q)

    def test_build_query_healthy(self):
        q = build_query({"verdict": "healthy"})
        self.assertIn("healthy", q.lower())

    def test_diagnosis_from_physics_adapter(self):
        d = types.SimpleNamespace(
            verdict="outer_race", severity="warning", health_index=55.0,
            shaft={"rpm": 2002}, iso={"zone": "C"},
            matches=[{"label": "BPFO x1", "peak_hz": 107.3, "amp": 0.9},
                     {"label": "BPFO x2", "peak_hz": 214.6, "amp": 0.4}])
        out = diagnosis_from_physics(d)
        self.assertEqual(out["verdict"], "outer_race")
        self.assertEqual(out["iso_zone"], "C")
        self.assertEqual(out["shaft_rpm"], 2002)
        self.assertEqual(out["matched"][0]["label"], "BPFO x1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
