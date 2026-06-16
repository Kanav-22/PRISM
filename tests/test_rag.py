"""
tests/test_rag.py - fast unit tests for RAG pure functions (no chroma/index).
Run: python -m unittest tests.test_rag
"""
from __future__ import annotations

import types
import unittest

import rag.advisor as advisor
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


class TestAnswer(unittest.TestCase):
    """The free-form chatbot answer(). Retrieval is monkeypatched so this stays a
    pure unit test (no chroma index, no live LLM): backend='template' surfaces the
    retrieved knowledge verbatim and cites unique, sorted sources."""

    def setUp(self):
        self._orig = advisor.retrieve
        advisor.retrieve = lambda q, **k: [
            {"text": "BPFO is the ball pass frequency, outer race.",
             "source": "bearing_fault_kb.txt", "distance": 0.1},
            {"text": "PRISM physics is ground truth; the model confirms.",
             "source": "prism_system_overview.txt", "distance": 0.2},
            {"text": "BPFO repeats with each ball passing the outer-race defect.",
             "source": "bearing_fault_kb.txt", "distance": 0.3},
        ]

    def tearDown(self):
        advisor.retrieve = self._orig

    def test_template_answer_is_grounded_and_cited(self):
        r = advisor.answer("what is bpfo?", backend="template")
        self.assertTrue(r["answer"])
        self.assertEqual(r["backend"], "template")
        # citations: unique + sorted, drawn from the retrieved sources
        self.assertEqual(r["citations"], sorted(set(r["citations"])))
        self.assertEqual(set(r["citations"]),
                         {"bearing_fault_kb.txt", "prism_system_overview.txt"})
        # the answer surfaces a source tag (grounding is visible)
        self.assertIn("[bearing_fault_kb.txt]", r["answer"])

    def test_empty_question_still_retrieves(self):
        r = advisor.answer("", backend="template")
        self.assertTrue(r["citations"])

    def test_context_reading_is_injected(self):
        ctx = {"verdict": "outer_race", "severity": "critical", "health_index": 30,
               "shaft_rpm": 1500, "iso_zone": "D", "bearing": "SKF 6203",
               "matched": [{"label": "BPFO x1", "hz": 76.3}],
               "modulation": {"family": "BPFO", "depth_pct": 44.3},
               "model": {"predicted": "outer_race", "confidence": 0.99, "agree": True}}
        r = advisor.answer("explain this", context=ctx, backend="template")
        a = r["answer"]
        # the operator's actual numbers are surfaced for the reading
        self.assertIn("CURRENT READING", a)
        self.assertIn("outer_race", a)
        self.assertIn("BPFO x1", a)
        self.assertIn("SKF 6203", a)
        self.assertIn("AGREE", a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
