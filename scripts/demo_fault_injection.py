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

RNG = np.random.default_rng(42)   # reproducible


def _impulse_response(fs: float, f_res: float, tau: float, n_kernel: int) -> np.ndarray:
    """A decaying sinusoid kernel = one bearing impact ringing the structure."""
    tt = np.arange(n_kernel) / fs
    return np.exp(-tt / tau) * np.sin(2 * np.pi * f_res * tt)


def synth_acc(fault_type: str, fr: float, geom, fs: float, n: int) -> np.ndarray:
    """Accelerometer signal (m/s^2) with the given fault injected."""
    t = np.arange(n) / fs
    acc = 0.05 * np.sin(2 * np.pi * fr * t)              # shaft 1X
    acc = acc + 0.02 * RNG.standard_normal(n)            # background noise

    if fault_type == "normal":
        return acc

    funds = ff.fundamental_frequencies(fr, geom)
    f0 = {"outer_race": funds["BPFO"],
          "inner_race": funds["BPFI"],
          "ball_fault": funds["BSF"]}[fault_type]
    f_mod = {"outer_race": 0.0,
             "inner_race": fr,            # inner race rotates through load zone
             "ball_fault": funds["FTF"]}[fault_type]

    # impulse train at f0, optionally amplitude-modulated at f_mod
    spacing = max(1, int(round(fs / f0)))
    imp = np.zeros(n)
    idx = np.arange(0, n, spacing)
    amp = np.ones(len(idx))
    if f_mod > 0:
        amp = 1.0 + 0.8 * np.cos(2 * np.pi * f_mod * (idx / fs))
    imp[idx] = amp

    kernel = _impulse_response(fs, f_res=5000.0, tau=0.0008, n_kernel=int(0.01 * fs))
    fault = np.convolve(imp, kernel)[:n]
    fault = 0.4 * fault / (np.max(np.abs(fault)) + 1e-12)   # scale to clear SNR
    return acc + fault


def write_oros(path: Path, channels: dict[str, np.ndarray], fs: float) -> None:
    """Write a genuine OROS .txt: latin-1, m/s^2 unit, trailing tab, and an
    intentionally OVERSTATED Number_of_points (to exercise the loader's
    trust-actual-rows rule)."""
    names = list(channels)
    data = np.column_stack([channels[k] for k in names])
    n = data.shape[0]
    units = {"acc": "m/s\xb2", "vel": "m/s", "dis1": "m", "dis2": "m",
             "sync": "V"}
    with open(path, "w", encoding="latin-1", errors="replace") as f:
        f.write("BEGIN_HEADER\nEND_HEADER\nBEGIN_INFO\n")
        f.write(f"Sampling_frequency\t{fs:.5e}\n")
        f.write(f"Number_of_tracks\t{len(names)} \n")
        f.write(f"Number_of_points\t{n * 10} \n")          # OVERSTATED on purpose
        f.write("Track\t" + "".join(f"{i+1} \t" for i in range(len(names))) + "\n")
        f.write("Name\t" + "\t".join(names) + "\t\n")
        f.write("Unit\t" + "\t".join(units.get(k, "") for k in names) + "\t\n")
        f.write("END_INFO\nBEGIN_DATA\n")
    # append data fast: trailing tab via newline="\t\n"
    with open(path, "a", encoding="latin-1") as f:
        np.savetxt(f, data, fmt="%.5e", delimiter="\t", newline="\t\n")
        f.write("END_DATA\n")


def make_recording(fault_type: str, path: Path, cfg: dict) -> None:
    fs = float(cfg["source"]["source_fs"])     # 51200
    rpm = float(cfg["shaft"]["rpm"])
    fr = rpm / 60.0
    geom = ff.BearingGeometry.from_config(cfg)
    n = int(3.0 * fs)                           # 3 seconds
    t = np.arange(n) / fs

    acc = synth_acc(fault_type, fr, geom, fs, n)
    vel = 0.0028 * np.sin(2 * np.pi * fr * t) + 0.0005 * RNG.standard_normal(n)  # ~2 mm/s -> ISO A/B
    dis1 = 5e-6 * RNG.standard_normal(n)        # low-level: orbit stays quiet
    dis2 = 5e-6 * RNG.standard_normal(n)
    sync = -np.ones(n)
    write_oros(path, {"acc": acc, "vel": vel, "dis1": dis1, "dis2": dis2,
                      "sync": sync}, fs)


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
        print(f"        confirmed families: {confirmed or 'none'}; "
              f"1X est {d.shaft['fr_est_hz']:.2f} Hz; ISO {d.iso['zone']}")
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
