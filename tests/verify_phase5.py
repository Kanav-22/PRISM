"""
verify_phase5.py - Phase 5 acceptance check (RAG advisor).

Run from the repo root:
    python -m tests.verify_phase5

Checks:
  1. The knowledge base ingests into the ChromaDB vector store.
  2. The advisor turns a diagnosis into advice that RETRIEVES relevant knowledge and
     CITES its sources (non-gimmicky RAG - grounded, not invented).
  3. LIVE integration: a real physics.diagnose() result on the healthy sample is fed
     straight into the advisor (the advisor consumes the actual pipeline numbers).

Uses the offline 'template' backend so it runs with no API key. A hosted LLM is a
one-line config switch (rag.llm_backend) plus an env-var key. ASCII-only output.
"""
from __future__ import annotations

import sys

from config import load_config
from physics.diagnose import diagnose
from rag.advisor import advise, diagnosis_from_physics
from rag.ingest import build_index
from tests.verify_phase0 import find_healthy_recording


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 5 verification (RAG advisor)")
    print("=" * 70)
    cfg = load_config()

    # 1. ingest
    n_chunks = build_index(cfg=cfg, verbose=False)
    c_index = n_chunks > 0
    print(f"\n[1] knowledge base indexed: {n_chunks} chunks  [{'OK' if c_index else 'FAIL'}]")

    # 2. advice on a fault diagnosis, grounded + cited
    fault = {"verdict": "outer_race", "severity": "warning", "health_index": 55,
             "shaft_rpm": 2002, "iso_zone": "C",
             "matched": [{"label": "BPFO x1", "hz": 107.3},
                         {"label": "BPFO x2", "hz": 214.6}]}
    rep = advise(fault, cfg=cfg)
    c_adv = (len(rep["advice"]) > 0 and len(rep["citations"]) >= 1
             and len(rep["retrieved"]) > 0)
    # grounding: retrieved knowledge is actually relevant to the diagnosis
    c_ground = any(("outer" in r["text"].lower() or "bpfo" in r["text"].lower())
                   for r in rep["retrieved"])
    print(f"\n[2] advisor on outer_race/ISO-C diagnosis:")
    print(f"    backend={rep['backend']}  citations={rep['citations']}")
    print(f"    grounded-in-relevant-source={c_ground}  "
          f"[{'OK' if (c_adv and c_ground) else 'FAIL'}]")

    # 3. LIVE: real physics diagnosis -> advisor
    rec = find_healthy_recording()
    c_live = False
    if rec is not None:
        d = diagnose(rec, manual_rpm=float(cfg["shaft"]["rpm"]))
        live = advise(diagnosis_from_physics(d), cfg=cfg)
        c_live = len(live["advice"]) > 0 and len(live["citations"]) >= 1
        print(f"\n[3] LIVE physics.diagnose -> advisor:")
        print(f"    diagnosis verdict={d.verdict} severity={d.severity} "
              f"ISO={d.iso['zone'] if d.iso else '-'}")
        print(f"    advice citations={live['citations']}  [{'OK' if c_live else 'FAIL'}]")
    else:
        print("\n[3] LIVE: no healthy recording found  [FAIL]")

    print("\n--- example advice (offline template) ---")
    print(rep["advice"][:600])

    print("\n--- PHASE 5 CRITERIA ---")
    print(f"  [{'PASS' if c_index else 'FAIL'}] knowledge base ingested into vector store")
    print(f"  [{'PASS' if (c_adv and c_ground) else 'FAIL'}] advice retrieves relevant knowledge and cites sources")
    print(f"  [{'PASS' if c_live else 'FAIL'}] advisor consumes a LIVE physics diagnosis")

    passed = c_index and c_adv and c_ground and c_live
    print("\n" + "=" * 70)
    print("PHASE 5 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
