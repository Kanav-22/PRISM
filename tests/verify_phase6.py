"""
verify_phase6.py - Phase 6 acceptance check (API + integration).

Run from the repo root:
    python -m tests.verify_phase6

Checks:
  1. API /health and /diagnose: an uploaded recording -> physics verdict + cited
     advice, persisted to storage; /diagnoses/latest returns it; /ws sends latest.
  2. Watcher: a file dropped in the incoming folder is processed EXACTLY ONCE
     (the watcher is the sole processor of the watched folder - V1 race fix).
  3. Intelligence layer: a stream of fault predictions yields consensus + a
     CRITICAL severity (consensus/progression/severity working together).

Uses a temp in-memory store (no repo db pollution) and cleans up incoming files.
ASCII-only output.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from api.main import app
from api.watcher import _mark_path, process_incoming_once
from config import resolve_path
from intelligence.orchestrator import PrismIntelligence
from storage.store import SQLiteStore
from tests.test_api import _synth_oros
from tests.verify_phase0 import find_healthy_recording


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 6 verification (API + integration)")
    print("=" * 70)

    store = SQLiteStore(":memory:")
    app.state.store = store
    client = TestClient(app)

    # 1. API
    h = client.get("/health").json()
    c_health = h.get("status") == "ok"
    sample = find_healthy_recording()
    c_diag = c_latest = c_ws = False
    if sample is not None:
        with open(sample, "rb") as f:
            r = client.post("/diagnose", files={"file": (sample.name, f, "text/plain")})
        body = r.json()
        c_diag = (r.status_code == 200 and "diagnosis" in body
                  and "advice" in body and len(body["advice"]["citations"]) >= 1)
        latest = client.get("/diagnoses/latest").json()
        c_latest = "verdict" in latest
        with client.websocket_connect("/ws") as ws:
            c_ws = ws.receive_json().get("event") == "latest"
        print(f"\n[1] API: health={c_health} diagnose={c_diag} "
              f"(verdict={body['diagnosis']['verdict']}, "
              f"advice_backend={body['advice']['backend']}) latest={c_latest} ws={c_ws}")
    else:
        print("\n[1] API: no healthy sample found")

    # 2. Watcher: drop a synthetic file, process once, ensure no reprocess
    incoming = resolve_path("paths.incoming_dir")
    incoming.mkdir(parents=True, exist_ok=True)
    drop = incoming / "_verify6_drop_1500rpm.txt"   # rpm in name (Bug 3.1 fix)
    _synth_oros(drop, n=76800)

    def _names(reports):
        return {r["diagnosis"]["source_file"] for r in reports}

    first = process_incoming_once(store=store, verbose=False)
    second = process_incoming_once(store=store, verbose=False)
    # process-once: our file is handled on the first pass and NOT again on the second
    c_watch = (drop.name in _names(first)) and (drop.name not in _names(second))
    print(f"[2] watcher: '{drop.name}' processed-on-first={drop.name in _names(first)}, "
          f"reprocessed-on-second={drop.name in _names(second)} (process-once={c_watch})")
    # cleanup
    for p in (drop, _mark_path(drop)):
        try:
            p.unlink()
        except OSError:
            pass

    # 3. Intelligence stream -> consensus + CRITICAL
    intel = PrismIntelligence()
    out = None
    for _ in range(6):
        out = intel.process(np.array([0.02, 0.95, 0.02, 0.01]))  # class 1 strong
    c_intel = (out["consensus_class"] == 1 and out["severity"]["level"] == "CRITICAL")
    print(f"[3] intelligence: consensus_class={out['consensus_class']} "
          f"severity={out['severity']['level']} (working={c_intel})")

    store.close()
    app.state.store = None

    print("\n--- PHASE 6 CRITERIA ---")
    print(f"  [{'PASS' if c_health else 'FAIL'}] API /health")
    print(f"  [{'PASS' if (c_diag and c_latest and c_ws) else 'FAIL'}] /diagnose -> physics+advice+stored, /latest, /ws")
    print(f"  [{'PASS' if c_watch else 'FAIL'}] watcher processes a dropped file exactly once")
    print(f"  [{'PASS' if c_intel else 'FAIL'}] intelligence consensus + severity")

    passed = c_health and c_diag and c_latest and c_ws and c_watch and c_intel
    print("\n" + "=" * 70)
    print("PHASE 6 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
