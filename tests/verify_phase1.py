"""
verify_phase1.py - Phase 1 acceptance check (Project Guide section 11).

Run from the repo root:
    python -m tests.verify_phase1

PASS criteria (the PHYSICS bearing engine on the healthy recording):
  1. shaft 1X estimate ~ RPM/60 (within tolerance)
  2. NO bearing-fault family confirmed above threshold
  3. bearing verdict == "healthy"
  4. envelope spectrum produced (clean envelope, peaks resolvable)

The overall machine state (ISO zone / orbit) is printed transparently but is NOT
a Phase-1 gate: the current data/zht1_raw recording is a PLACEHOLDER sample with
high overall vibration (a strong 4X shaft harmonic). It will be replaced by a real
lab healthy reading; re-run this then to confirm a clean overall state too.

ASCII-only output.
"""
from __future__ import annotations

import sys

from config import load_config
from physics.diagnose import diagnose, print_report
from tests.verify_phase0 import find_healthy_recording

SHAFT_TOL_PCT = 2.0   # 1X estimate must be within this % of RPM/60


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 1 verification (physics engine)")
    print("=" * 70)

    cfg = load_config()
    rec_path = find_healthy_recording()
    if rec_path is None:
        print("[FAIL] no OROS .txt recording found under data/zht1_raw/")
        return 1

    rpm = float(cfg["shaft"]["rpm"])
    d = diagnose(rec_path, manual_rpm=rpm)
    print_report(d)

    # --- evaluate the Phase 1 core criteria ---
    fr_expected = rpm / 60.0
    fr_est = d.shaft["fr_est_hz"]
    dev_pct = 100.0 * abs(fr_est - fr_expected) / fr_expected
    c1 = dev_pct <= SHAFT_TOL_PCT
    confirmed = [f for f, fd in d.fault_families.items() if fd.get("confirmed")]
    c2 = len(confirmed) == 0
    c3 = d.verdict == "healthy"
    c4 = len(d.envelope_peaks) > 0

    print("\n--- PHASE 1 CRITERIA ---")
    print(f"  [{'PASS' if c1 else 'FAIL'}] shaft 1X estimate {fr_est:.3f} Hz vs "
          f"RPM/60 {fr_expected:.3f} Hz (dev {dev_pct:.2f}% <= {SHAFT_TOL_PCT}%)")
    print(f"  [{'PASS' if c2 else 'FAIL'}] no bearing fault confirmed "
          f"(confirmed families: {confirmed or 'none'})")
    print(f"  [{'PASS' if c3 else 'FAIL'}] bearing verdict == healthy "
          f"(got '{d.verdict}')")
    print(f"  [{'PASS' if c4 else 'FAIL'}] envelope spectrum produced "
          f"({len(d.envelope_peaks)} peaks)")

    if d.severity != "healthy":
        print(f"\n  NOTE: overall severity is '{d.severity}' (health {d.health_index:.0f}) "
              f"- driven by the placeholder sample's elevated vibration, NOT a bearing "
              f"fault. Re-check with the real lab healthy reading.")

    passed = c1 and c2 and c3 and c4
    print("\n" + "=" * 70)
    print("PHASE 1 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
