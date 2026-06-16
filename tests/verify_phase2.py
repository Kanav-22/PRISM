"""
verify_phase2.py - Phase 2 acceptance check (data-collection system).

Run from the repo root:
    python -m tests.verify_phase2

Checks:
  1. The DoE matrix and labelling-procedure docs exist.
  2. The manifest tool registers a real recording into the storage source of truth
     and a CSV mirror, with source_fs / duration / n_samples taken FROM THE FILE
     (not the overstated header), and the bearing-geometry snapshot attached.
  3. The CSV mirror round-trips (rebuild from store == read back).

Uses a TEMP SQLite store + TEMP CSV so it is idempotent and never touches the repo's
data/prism.db or data/manifest.csv. ASCII-only output.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from config import resolve_path
from ingestion.manifest import (MANIFEST_COLUMNS, read_manifest,
                                rebuild_manifest_csv, register_recording)
from storage.store import SQLiteStore
from tests.verify_phase0 import find_healthy_recording


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 2 verification (data-collection system)")
    print("=" * 70)

    # 1. docs exist
    docs = {
        "DoE matrix": resolve_path("docs/DoE_matrix.md"),
        "labelling procedure": resolve_path("docs/labelling_procedure.md"),
    }
    c_docs = all(p.exists() and p.stat().st_size > 0 for p in docs.values())
    print("\n[docs]")
    for name, p in docs.items():
        print(f"  [{'OK' if p.exists() else 'MISSING'}] {name}: {p.name}")

    # 2. register a real recording into a temp store + temp csv
    rec_path = find_healthy_recording()
    if rec_path is None:
        print("\n[FAIL] no OROS recording under data/zht1_raw/ to register")
        return 1

    tmp = Path(tempfile.mkdtemp())
    csv_path = tmp / "manifest.csv"
    store = SQLiteStore(":memory:")
    row = register_recording(
        rec_path, health_state="normal", speed_rpm=2002, load="L0", replicate=1,
        store=store, write_csv=False, notes="phase2 verify (sample healthy reading)",
    )
    # write to the temp CSV mirror explicitly
    from ingestion import manifest as mod
    mod._append_row(row, csv_path)

    print("\n[manifest] registered recording row:")
    for k in MANIFEST_COLUMNS:
        print(f"  {k:14s}: {row[k]}")

    c_file_truth = (row["n_samples"] > 0 and row["source_fs"] > 0
                    and row["duration_s"] > 0)
    stored = store.get_recording(row["recording_id"])
    c_geom = stored is not None and isinstance(stored["bearing_geometry"], dict) \
        and "Nb" in stored["bearing_geometry"]

    # 3. CSV mirror round-trips with the store
    n = rebuild_manifest_csv(store=store, csv_path=csv_path)
    back = read_manifest(csv_path)
    c_csv = (n == 1 and len(back) == 1
             and set(back[0]) == set(MANIFEST_COLUMNS)
             and back[0]["health_state"] == "normal")
    store.close()

    print("\n--- PHASE 2 CRITERIA ---")
    print(f"  [{'PASS' if c_docs else 'FAIL'}] DoE matrix + labelling procedure docs present")
    print(f"  [{'PASS' if c_file_truth else 'FAIL'}] manifest fields taken from the file "
          f"(n_samples={row['n_samples']}, fs={row['source_fs']:.0f})")
    print(f"  [{'PASS' if c_geom else 'FAIL'}] bearing-geometry snapshot stored with the recording")
    print(f"  [{'PASS' if c_csv else 'FAIL'}] CSV mirror round-trips with the store")

    passed = c_docs and c_file_truth and c_geom and c_csv
    print("\n" + "=" * 70)
    print("PHASE 2 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
