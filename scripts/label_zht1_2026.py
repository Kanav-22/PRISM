"""
label_zht1_2026.py - physics sign-off labelling for the zht1_2026 campaign
(docs/labelling_procedure.md, executed 2026-06-13 with CONFIRMED SKF 6001 geometry
[updated to SKF 6203 2026-06-14]; tuned detection chain: shaft-comb precedence, kurtogram-band
envelope, 15% modulation-depth gate).

Policy (human-signed 2026-06-13, in-session):
  healthy rows            -> 'normal'    (all 30 diagnose clean)
  BPFO confirmed by physics -> 'outer_race'
  SUB-THRESHOLD KEEP LIST -> 'outer_race' (BPFO fundamental above the 15%
      depth bar but missing the harmonic series; provenance = same physically
      defective bearing, same session, user-confirmed). Marked in notes.
  everything else         -> stays 'defective_bpfo' (NOT a model class ->
      auto-excluded from training by model/datamodule; kept as an
      evaluation-only challenge set). Reason recorded in notes.

Evidence (BPFO orders / modulation depth / ISO zone / verdict) is re-derived
per file by physics.diagnose and appended to the manifest notes so every label
is traceable. Updates SQLite (source of truth) and rebuilds the CSV mirror.

Run from repo root:  python -m scripts.label_zht1_2026
ASCII-only output.
"""
from __future__ import annotations

from collections import Counter

from config import load_config
from ingestion.manifest import read_manifest, rebuild_manifest_csv
from physics.diagnose import diagnose
from storage.store import get_store

# Human-signed keep list (sub-threshold BPFO evidence + provenance).
SUBTHRESHOLD_KEEP = {
    "defective_2700r_1_load.txt",   # BPFO x1 @ 28.5% depth
    "defective_2400r_1_load.txt",   # BPFO x1 @ 23.8% depth
    "defective_1500r_2_load2.txt",  # BPFO x1 @ 19.2% depth
}

EXCLUDE_NOTE = ("EXCLUDED from training (human sign-off 2026-06-13): no "
                "physics-confirmable fault signature at the sensor; kept as "
                "evaluation-only challenge data")
SUBTHRESHOLD_NOTE = ("sub-threshold BPFO kept by human sign-off 2026-06-13: "
                     "fundamental above the 15% depth gate, harmonic series "
                     "incomplete; provenance = same defective bearing/session")


def main() -> int:
    cfg = load_config()
    rows = read_manifest()
    if not rows:
        print("[label] FAIL: manifest is empty - run register_zht1_2026 first")
        return 1

    store = get_store(cfg)
    counts: Counter = Counter()
    try:
        for r in rows:
            rid = int(r["recording_id"])
            fname = r["oros_file"].replace("\\", "/").rsplit("/", 1)[-1]
            rpm = float(r["speed_rpm"])
            d = diagnose(r["oros_file"], manual_rpm=rpm)
            bpfo = d.fault_families.get("BPFO", {})
            evidence = (f"evidence 2026-06-13: verdict={d.verdict}; "
                        f"BPFO orders={bpfo.get('orders', [])} "
                        f"depth={bpfo.get('mod_depth_pct', 0.0):.1f}%; "
                        f"ISO {d.iso['zone'] if d.iso else '-'}; "
                        f"1X est {d.shaft['fr_est_hz']:.2f} Hz")

            old_state = r["health_state"]
            if old_state == "healthy":
                new_state = "normal"
                if d.verdict != "healthy":
                    print(f"[label] WARNING {fname}: healthy row but verdict "
                          f"'{d.verdict}' - NOT relabelled, flagged for review")
                    new_state = old_state
                    evidence += "; REVIEW: verdict disagrees with healthy"
            elif bpfo.get("confirmed"):
                new_state = "outer_race"
            elif fname in SUBTHRESHOLD_KEEP:
                new_state = "outer_race"
                evidence = SUBTHRESHOLD_NOTE + "; " + evidence
            else:
                new_state = old_state          # stays defective_bpfo = excluded
                evidence = EXCLUDE_NOTE + "; " + evidence

            base_notes = (r.get("notes") or "").strip()
            notes = (base_notes + "; " if base_notes else "") + evidence
            store.update_recording(rid, health_state=new_state, notes=notes)
            counts[(old_state, new_state)] += 1
            print(f"[label] id={rid:>3} {fname:<38} {old_state:>14} -> {new_state}")

        n = rebuild_manifest_csv(store=store, cfg=cfg)
        print()
        print("[label] ============ SUMMARY ============")
        for (old, new), c in sorted(counts.items()):
            tag = " (EXCLUDED from training)" if new == "defective_bpfo" else ""
            print(f"[label]   {old:>14} -> {new:<14} x{c}{tag}")
        print(f"[label] CSV mirror rebuilt: {n} rows")
        trainable = sum(c for (o, nw), c in counts.items()
                        if nw in cfg["classes"]["names"])
        print(f"[label] trainable recordings: {trainable}")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
