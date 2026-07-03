"""
demo_fault_injection.py - controlled validation of the physics engine.

The Phase-1 healthy verify proves NO false positive. This demo proves the other
half: the engine correctly NAMES a real bearing fault. We synthesize OROS .txt
recordings with known fault signatures (using the ZHT1 geometry from config),
write them as genuine OROS files (latin-1, m/s^2 unit, trailing tab, overstated
header point count), and run the FULL ingestion -> diagnose pipeline.

Fault model (classic bearing signature): an impulse train at the fault frequency,
each impulse exciting a structural resonance (in the envelope band) that decays.
  outer_race -> impulses at BPFO (race fixed in load zone, constant amplitude)
  inner_race -> impulses at BPFI, amplitude-modulated at shaft fr -> +/- fr sidebands
  ball_fault -> impulses at BSF, amplitude-modulated at cage FTF
  normal     -> no impulses (control; must stay healthy)

Ground truth is independent of detection: we inject a physical impulse train; the
FFT / Hilbert-envelope / peak-detect / frequency-matching pipeline must recover it.

Run from repo root:  python -m scripts.demo_fault_injection
ASCII-only output.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np

from config import load_config
from physics import fault_frequencies as ff
from physics.diagnose import diagnose
# The synthesis + OROS writer now live in the twin/ package (Phase G) - ONE copy,
# reused by both the live twin engine and this validation demo. Re-exported below
# so any caller importing them from this script keeps working.
from twin.signals import synth_acc, synth_channels  # noqa: F401
from twin.writer import write_oros  # noqa: F401

RNG = np.random.default_rng(42)   # reproducible


def make_recording(fault_type: str, path: Path, cfg: dict) -> None:
    fs = float(cfg["source"]["source_fs"])     # 51200
    rpm = float(cfg["shaft"]["rpm"])
    chans = synth_channels(fault_type, rpm, fs, severity="warning",
                           duration_s=3.0, rng=RNG, cfg=cfg)
    write_oros(path, chans, fs)


def main() -> int:
    cfg = load_config()
    rpm = float(cfg["shaft"]["rpm"])
    geom = ff.BearingGeometry.from_config(cfg)
    funds = ff.fundamental_frequencies(rpm / 60.0, geom)
    print("=" * 70)
    print("PRISM_BEST  ::  fault-injection demo (validates the physics engine)")
    print("=" * 70)
    geom_tag = "ESTIMATED" if cfg["bearing"].get("estimated", True) else "CONFIRMED"
    print(f"ZHT1 geometry ({geom_tag}): Nb={geom.Nb} Bd={geom.Bd} Pd={geom.Pd} "
          f"theta={geom.theta_deg}deg")
    print(f"shaft {rpm:.0f} rpm -> BPFO={funds['BPFO']:.1f} BPFI={funds['BPFI']:.1f} "
          f"BSF={funds['BSF']:.1f} Hz")
    print()

    cases = [
        ("normal", "healthy"),
        ("outer_race", "outer_race"),
        ("inner_race", "inner_race"),
        ("ball_fault", "ball_fault"),
    ]
    tmp = Path(tempfile.gettempdir()) / "prism_demo"
    tmp.mkdir(exist_ok=True)
    n_pass = 0
    for fault_type, expected in cases:
        path = tmp / f"demo_{fault_type}.txt"
        make_recording(fault_type, path, cfg)
        d = diagnose(path, manual_rpm=rpm)
        confirmed = [f for f, fd in d.fault_families.items() if fd.get("confirmed")]
        ok = (d.verdict == expected)
        n_pass += ok
        print(f"[{'PASS' if ok else 'FAIL'}] injected {fault_type:11s} "
              f"-> verdict '{d.verdict}'  (expected '{expected}')")
        iso_zone = d.iso["zone"] if d.iso else "n/a (vel not routed)"
        print(f"        confirmed families: {confirmed or 'none'}; "
              f"1X est {d.shaft['fr_est_hz']:.2f} Hz; ISO {iso_zone}")
        try:
            path.unlink()
        except OSError:
            pass

    print("\n" + "=" * 70)
    print(f"DEMO RESULT: {n_pass}/{len(cases)} cases correct")
    print("=" * 70)
    return 0 if n_pass == len(cases) else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
