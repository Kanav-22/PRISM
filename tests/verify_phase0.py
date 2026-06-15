"""
verify_phase0.py - Phase 0 acceptance check (Project Guide section 11).

Run from the repo root:
    python -m tests.verify_phase0

PASS criteria: the healthy OROS recording under data/zht1_raw/ loads and prints
the correct channel count, sampling rate, and duration. Also exercises the rest
of the ingestion + storage wiring (routing, resample, windowing, SQLite) so the
whole foundation is shown working end to end. ASCII-only output.
"""
from __future__ import annotations

import sys
from pathlib import Path

from config import load_config, resolve_path
from ingestion.oros_loader import ascii_safe, is_oros_file, load_oros
from ingestion.resample import resample_signal
from ingestion.windowing import make_windows, revolutions_spanned
from storage.store import SQLiteStore


def find_healthy_recording() -> Path | None:
    """First OROS .txt under data/zht1_raw/, preferring a 'normal' folder."""
    raw_dir = resolve_path("paths.zht1_raw_dir")
    candidates = sorted(raw_dir.rglob("*.txt"))
    if not candidates:
        return None
    normal = [c for c in candidates if "normal" in str(c).lower()]
    for c in (normal + candidates):
        if is_oros_file(c):
            return c
    return None


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 0 verification")
    print("=" * 70)

    cfg = load_config()
    print("\n[config] single source of truth loaded:")
    print(f"  source_fs (nominal) : {cfg['source']['source_fs']} Hz")
    print(f"  model_fs            : {cfg['resample']['model_fs']} Hz")
    print(f"  classes             : {cfg['classes']['names']}")
    print(f"  bearing ESTIMATED   : {cfg['bearing']['estimated']}  "
          f"(Nb={cfg['bearing']['Nb']}, Bd={cfg['bearing']['Bd']}, "
          f"Pd={cfg['bearing']['Pd']}, theta={cfg['bearing']['theta_deg']} deg)")
    print(f"  routing             : {cfg['routing']}")

    rec_path = find_healthy_recording()
    if rec_path is None:
        print("\n[FAIL] no OROS .txt recording found under data/zht1_raw/")
        return 1
    print(f"\n[load] healthy recording: {rec_path.relative_to(resolve_path('.'))}")

    rec = load_oros(rec_path)

    # ---- the three required Phase-0 facts ----
    print("\n--- REQUIRED PHASE 0 OUTPUTS ---")
    print(f"  channel count : {rec.n_tracks}")
    print(f"  channel names : {[ascii_safe(n) for n in rec.channel_names]}")
    print(f"  sampling rate : {rec.fs:.0f} Hz")
    print(f"  duration      : {rec.duration_s:.2f} s  ({rec.n_samples:,} samples)")
    if rec.header_overstated:
        print(f"  header check  : Number_of_points claimed {rec.claimed_n_points:,}"
              f" -> IGNORED, actual rows {rec.n_samples:,} used (loader trusts data)")

    # ---- prove the rest of the foundation wires together ----
    print("\n--- pipeline wiring sanity ---")
    acc = rec.channel("acc")
    model_fs = float(cfg["resample"]["model_fs"])
    acc_rs = resample_signal(acc, rec.fs, model_fs)
    rpm = float(cfg["shaft"]["rpm"])
    ws = int(cfg["windowing"]["window_size"])
    print(f"  window spans  : {revolutions_spanned(ws, model_fs, rpm):.1f} shaft revs "
          f"at {rpm} rpm (config window_size={ws})")
    windows = make_windows(acc_rs, fs=model_fs, rpm=rpm)
    print(f"  windows       : {windows.shape} (normalized per window)")

    # ---- storage interface round-trip (in-memory, no file written) ----
    store = SQLiteStore(":memory:")
    rid = store.add_recording(
        oros_file=str(rec_path), health_state="normal", speed_rpm=rpm,
        source_fs=rec.fs, duration_s=rec.duration_s, n_samples=rec.n_samples,
        bearing_geometry={k: cfg["bearing"][k] for k in ("Nb", "Bd", "Pd", "theta_deg")},
    )
    did = store.add_diagnosis(recording_id=rid, source="physics",
                              verdict="(label TBD in Phase 1)")
    ok_store = store.get_recording(rid) is not None and store.latest_diagnosis(rid) is not None
    store.close()
    print(f"  storage       : recording#{rid}, diagnosis#{did}, "
          f"round-trip {'OK' if ok_store else 'FAILED'}")

    passed = (rec.n_tracks >= 4 and rec.fs > 0 and rec.duration_s > 0
              and windows.shape[0] > 0 and ok_store)
    print("\n" + "=" * 70)
    print("PHASE 0 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
