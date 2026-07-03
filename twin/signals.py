"""
twin/signals.py - synthesize the channels of a digital-twin recording.

The fault model is the classic bearing signature (same physics the engine is
validated against in scripts/demo_fault_injection.py, promoted here): an impulse
train at the fault frequency, each impulse exciting a structural resonance in the
envelope band that decays. Ground truth is independent of detection - we inject a
physical impulse train and the FFT / Hilbert-envelope / peak-match pipeline must
recover it.

  normal      -> no impulses (control; must stay healthy)
  outer_race  -> impulses at BPFO (race fixed in load zone; constant amplitude)
  inner_race  -> impulses at BPFI, amplitude-modulated at shaft fr -> +/- fr sidebands
  ball_fault  -> impulses at BSF, amplitude-modulated at cage FTF

`severity` scales the fault impulse SNR on acc and the velocity RMS (ISO zone), so
a condition can be emitted healthy / warning / critical. Fault frequencies come
from physics.fault_frequencies (the single source of truth) - never re-derived.

ASCII-only console output.
"""
from __future__ import annotations

import numpy as np

from physics import fault_frequencies as ff

# The four conditions the twin can recreate (mirror config.classes.names order).
CONDITIONS = ("normal", "outer_race", "inner_race", "ball_fault")

# What physics.diagnose should call each injected condition (used by tests). Note
# the physics verdict for a clean bearing is "healthy", not "normal" (the class
# name); the fault verdicts match the class names.
VERDICT_BY_CONDITION = {
    "normal": "healthy",
    "outer_race": "outer_race",
    "inner_race": "inner_race",
    "ball_fault": "ball_fault",
}

# Fault impulse amplitude on acc (m/s^2-ish, pre-scaled) by severity. healthy keeps
# a fault sub-threshold; warning/critical clear the detection gate with margin.
_FAULT_AMP = {"healthy": 0.12, "warning": 0.40, "critical": 0.85}

# Target velocity RMS (mm/s) -> ISO 20816 zone A/B (healthy) .. D (critical).
_VEL_RMS_MMS = {"healthy": 1.8, "warning": 5.5, "critical": 12.5}

# Shaft load multiplier on overall vibration. Radial preload stiffens the bearing
# contact -> the shaft 1X, the fault impulses, and the ISO velocity all rise with
# load. Applied to acc (1X + fault) and to the velocity RMS (ISO zone).
_LOAD_MULT = {"none": 1.0, "light": 1.4, "heavy": 1.9}


def _impulse_response(fs: float, f_res: float, tau: float, n_kernel: int) -> np.ndarray:
    """A decaying sinusoid kernel = one bearing impact ringing the structure."""
    tt = np.arange(n_kernel) / fs
    return np.exp(-tt / tau) * np.sin(2 * np.pi * f_res * tt)


def synth_acc(condition: str, fr: float, geom, fs: float, n: int, *,
              severity: str = "warning", load: str = "none",
              rng: np.random.Generator | None = None) -> np.ndarray:
    """Accelerometer signal (m/s^2) with `condition` injected at `severity`, scaled
    by shaft `load` (none/light/heavy raises the 1X + fault vibration)."""
    rng = rng if rng is not None else np.random.default_rng()
    lmult = _LOAD_MULT.get(load, 1.0)
    t = np.arange(n) / fs
    acc = (0.05 * lmult) * np.sin(2 * np.pi * fr * t)   # shaft 1X (rises with load)
    acc = acc + 0.02 * rng.standard_normal(n)           # background noise

    if condition == "normal":
        return acc

    funds = ff.fundamental_frequencies(fr, geom)
    f0 = {"outer_race": funds["BPFO"],
          "inner_race": funds["BPFI"],
          "ball_fault": funds["BSF"]}[condition]
    f_mod = {"outer_race": 0.0,
             "inner_race": fr,            # inner race rotates through the load zone
             "ball_fault": funds["FTF"]}[condition]

    spacing = max(1, int(round(fs / f0)))
    imp = np.zeros(n)
    idx = np.arange(0, n, spacing)
    amp = np.ones(len(idx))
    if f_mod > 0:
        amp = 1.0 + 0.8 * np.cos(2 * np.pi * f_mod * (idx / fs))
    imp[idx] = amp

    kernel = _impulse_response(fs, f_res=5000.0, tau=0.0008, n_kernel=int(0.01 * fs))
    fault = np.convolve(imp, kernel)[:n]
    scale = _FAULT_AMP.get(severity, _FAULT_AMP["warning"]) * lmult
    fault = scale * fault / (np.max(np.abs(fault)) + 1e-12)
    return acc + fault


def synth_channels(condition: str, rpm: float, fs: float, *,
                   severity: str = "warning", load: str = "none",
                   duration_s: float = 3.0,
                   rng: np.random.Generator | None = None,
                   cfg: dict | None = None) -> dict[str, np.ndarray]:
    """Synthesize all OROS channels {acc, vel, dis1, dis2, sync} for one recording.

    acc carries the bearing fault (what the model + envelope physics consume). vel
    is scaled so its ISO velocity zone tracks `severity` and shaft `load`; dis1/dis2
    are a low-level quiet orbit. `normal` is always emitted healthy regardless of
    `severity` (but load still raises its overall vibration).
    """
    rng = rng if rng is not None else np.random.default_rng()
    geom = ff.BearingGeometry.from_config(cfg)
    fr = rpm / 60.0
    n = int(duration_s * fs)
    t = np.arange(n) / fs
    sev = "healthy" if condition == "normal" else severity
    lmult = _LOAD_MULT.get(load, 1.0)

    acc = synth_acc(condition, fr, geom, fs, n, severity=sev, load=load, rng=rng)
    # velocity: a 1X tone whose RMS hits the target ISO band (scaled by load). RMS(A
    # sin) = A/sqrt2, units m/s, so target_mm_s/1000 * sqrt2 is the amplitude in m/s.
    vel_amp = (_VEL_RMS_MMS.get(sev, _VEL_RMS_MMS["warning"]) * lmult
               / 1000.0) * np.sqrt(2.0)
    vel = vel_amp * np.sin(2 * np.pi * fr * t) + 0.0005 * rng.standard_normal(n)
    dis1 = 5e-6 * rng.standard_normal(n)        # quiet orbit (acc is the headline)
    dis2 = 5e-6 * rng.standard_normal(n)
    sync = -np.ones(n)
    return {"acc": acc, "vel": vel, "dis1": dis1, "dis2": dis2, "sync": sync}
