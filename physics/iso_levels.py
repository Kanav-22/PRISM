"""
iso_levels.py - ISO 20816 overall vibration severity assessment.

Input: the `vel` channel (velocity in m/s, sampled at source_fs).
Output: broadband velocity RMS in mm/s and a zone classification A/B/C/D.

ISO 20816 zones (broadband velocity RMS in mm/s):
  A  - Good (newly commissioned machines)
  B  - Acceptable for unrestricted long-term operation
  C  - Unsatisfactory; plan corrective action
  D  - Unacceptable; vibration may cause damage

Zone boundaries come from config["iso_20816"]["zone_boundaries"] (keys A_B, B_C,
C_D); they are NOT hardcoded here. All config access via load_config().

NOTE - broadband vs band-limited RMS:
  This module computes BROADBAND (full-spectrum) RMS on the mean-removed signal.
  ISO 20816 in practice uses a band-limited RMS over the relevant machine frequency
  range; broadband values may be higher due to out-of-band noise. The boundaries
  stored in config are provisional and should be confirmed against the actual machine
  class and standard edition when real data is available.

Public API (diagnose.py composes against these -- do not rename):
  velocity_rms_mm_s(vel_signal, *, unit="m/s") -> float
  iso_zone(v_rms_mm_s, *, boundaries=None, cfg=None) -> dict
  assess_iso(vel_signal, *, unit="m/s", cfg=None) -> dict

ASCII-only console output (CLAUDE.md rule 4).
Only numpy and the config package are used.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import butter, sosfiltfilt

from config import load_config


def _bandlimit(v: "np.ndarray", fs: float, band_hz) -> "np.ndarray":
    """Zero-phase Butterworth band-pass for ISO 20816 band-limited RMS.

    Returns v unchanged if the band is degenerate (e.g. fs too low for the band).
    The high edge is clamped below Nyquist.
    """
    lo, hi = float(band_hz[0]), float(band_hz[1])
    nyq = 0.5 * fs
    hi = min(hi, 0.99 * nyq)
    if lo <= 0.0:
        lo = 0.01
    if lo >= hi:
        return v
    sos = butter(4, [lo, hi], btype="bandpass", fs=fs, output="sos")
    return sosfiltfilt(sos, v)

# ---------------------------------------------------------------------------
# Zone descriptions (ASCII-only, standard ISO 20816 meaning)
# ---------------------------------------------------------------------------
_ZONE_DESCRIPTIONS: dict[str, str] = {
    "A": "Good - typical of newly commissioned machines",
    "B": "Acceptable for unrestricted long-term operation",
    "C": "Unsatisfactory - limited operation, plan corrective action",
    "D": "Unacceptable - vibration may cause damage",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def velocity_rms_mm_s(vel_signal: "np.ndarray", *, unit: str = "m/s",
                      fs: float | None = None, band_hz=None) -> float:
    """RMS of the velocity signal in mm/s.

    The DC offset (mean) is removed before computing RMS, so the result
    reflects only the AC (vibratory) component of the signal.

    If `fs` and `band_hz` are both given, the signal is band-limited to
    `band_hz` (ISO 20816 band-limited RMS) before the RMS is computed; otherwise
    a broadband RMS is returned.

    Parameters
    ----------
    vel_signal : array-like
        1-D velocity signal (in the units given by `unit`).
    unit : str
        "m/s"  - multiply by 1000.0 to convert to mm/s.
        "mm/s" - use as-is; no scaling applied.
    fs : float or None
        Sampling rate (Hz). Required for band-limiting.
    band_hz : (lo, hi) or None
        Pass-band in Hz for ISO band-limited RMS (e.g. [10, 1000]).

    Returns
    -------
    float
        Velocity RMS in mm/s (band-limited if fs and band_hz given, else broadband).
    """
    v = np.asarray(vel_signal, dtype=float)
    if v.ndim != 1:
        raise ValueError(
            f"velocity_rms_mm_s expects a 1-D signal, got shape {v.shape}"
        )
    if v.size == 0:
        raise ValueError("velocity_rms_mm_s: signal must not be empty")

    # Remove DC offset (mean) before RMS so only vibration is measured.
    v_ac = v - v.mean()

    # ISO 20816 band-limited RMS when fs + band provided.
    if fs is not None and band_hz is not None:
        v_ac = _bandlimit(v_ac, fs, band_hz)

    # RMS = sqrt(mean(v^2))
    rms = float(math.sqrt(float(np.mean(v_ac ** 2))))

    if unit == "m/s":
        rms_mm_s = rms * 1000.0
    elif unit == "mm/s":
        rms_mm_s = rms
    else:
        raise ValueError(
            f"velocity_rms_mm_s: unknown unit '{unit}'. "
            "Expected 'm/s' or 'mm/s'."
        )

    return rms_mm_s


def iso_zone(
    v_rms_mm_s: float,
    *,
    boundaries: dict | None = None,
    cfg: dict | None = None,
) -> dict:
    """Classify a velocity RMS value into an ISO 20816 zone.

    Parameters
    ----------
    v_rms_mm_s : float
        Broadband velocity RMS in mm/s.
    boundaries : dict or None
        Override the config boundaries. Must have keys A_B, B_C, C_D.
        Default: cfg["iso_20816"]["zone_boundaries"].
    cfg : dict or None
        Loaded config dict. If None, load_config() is called.

    Returns
    -------
    dict with keys:
        "v_rms_mm_s" : float  - the input value, unchanged
        "zone"       : str    - "A", "B", "C", or "D"
        "description": str    - plain-language meaning (ASCII-only)

    Zone rule (boundaries from config, e.g. A_B=2.8, B_C=7.1, C_D=18.0):
        zone A  if v_rms <= A_B
        zone B  if v_rms <= B_C
        zone C  if v_rms <= C_D
        zone D  otherwise
    """
    if boundaries is None:
        _cfg = cfg if cfg is not None else load_config()
        boundaries = _cfg["iso_20816"]["zone_boundaries"]

    a_b = float(boundaries["A_B"])
    b_c = float(boundaries["B_C"])
    c_d = float(boundaries["C_D"])

    v = float(v_rms_mm_s)

    if v <= a_b:
        zone = "A"
    elif v <= b_c:
        zone = "B"
    elif v <= c_d:
        zone = "C"
    else:
        zone = "D"

    return {
        "v_rms_mm_s": v,
        "zone": zone,
        "description": _ZONE_DESCRIPTIONS[zone],
    }


def assess_iso(
    vel_signal: "np.ndarray",
    *,
    unit: str = "m/s",
    fs: float | None = None,
    cfg: dict | None = None,
) -> dict:
    """Convenience: compute velocity RMS and classify in one call.

    When `fs` is given, the ISO 20816 band (cfg["iso_20816"]["band_hz"], default
    [10, 1000] Hz) is applied before the RMS (the standard band-limited measure);
    otherwise a broadband RMS is used.

    Parameters
    ----------
    vel_signal : array-like
        1-D velocity signal (in the units given by `unit`).
    unit : str
        "m/s" or "mm/s" (see velocity_rms_mm_s).
    fs : float or None
        Sampling rate (Hz). If given, enables ISO band-limited RMS.
    cfg : dict or None
        Loaded config dict. If None, load_config() is called.

    Returns
    -------
    dict - iso_zone() result plus {"band_hz", "method"} for transparency:
        {"v_rms_mm_s", "zone", "description", "band_hz", "method"}
    """
    _cfg = cfg if cfg is not None else load_config()
    band = _cfg["iso_20816"].get("band_hz") if fs is not None else None
    v_rms = velocity_rms_mm_s(vel_signal, unit=unit, fs=fs, band_hz=band)
    result = iso_zone(v_rms, cfg=_cfg)
    result["band_hz"] = list(band) if band is not None else None
    result["method"] = "band-limited" if band is not None else "broadband"
    return result


# ---------------------------------------------------------------------------
# __main__: smoke-test with synthetic signals of predictable RMS
# ---------------------------------------------------------------------------
# A sine wave of amplitude A has RMS = A / sqrt(2).
# To target a given RMS r_target (mm/s), set amplitude A = r_target * sqrt(2).
# Signals are generated in m/s (divided by 1000), then assess_iso converts.

if __name__ == "__main__":
    cfg = load_config()
    boundaries = cfg["iso_20816"]["zone_boundaries"]
    print("[iso_levels] Config boundaries (mm/s RMS):")
    print(f"  A/B = {boundaries['A_B']}  B/C = {boundaries['B_C']}  C/D = {boundaries['C_D']}")
    print()

    N = 4096
    t = np.linspace(0.0, 1.0, N, endpoint=False)

    # Target RMS values (mm/s): one in each zone
    # Zone A: ~1.4 mm/s  (well below 2.8)
    # Zone B: ~5.0 mm/s  (between 2.8 and 7.1)
    # Zone C: ~12.0 mm/s (between 7.1 and 18.0)
    # Zone D: ~25.0 mm/s (above 18.0)
    targets_mm_s = [1.4, 5.0, 12.0, 25.0]

    print("[iso_levels] Synthetic sine signals (unit = m/s):")
    print(f"  {'Target RMS (mm/s)':>20s}  {'Computed RMS (mm/s)':>22s}  {'Zone':>5s}  Description")
    print("  " + "-" * 80)

    for target in targets_mm_s:
        # Amplitude for this target RMS in m/s
        amplitude_m_s = (target / 1000.0) * math.sqrt(2.0)
        signal = amplitude_m_s * np.sin(2.0 * math.pi * 50.0 * t)  # 50 Hz tone

        result = assess_iso(signal, unit="m/s", cfg=cfg)
        print(
            f"  {target:>20.1f}  "
            f"{result['v_rms_mm_s']:>22.4f}  "
            f"{result['zone']:>5s}  "
            f"{result['description']}"
        )

    print()

    # Also exercise boundaries directly
    print("[iso_levels] Boundary check via iso_zone():")
    bnd_tests = [
        (boundaries["A_B"] - 0.01, "A"),
        (boundaries["A_B"] + 0.01, "B"),
        (boundaries["B_C"] - 0.01, "B"),
        (boundaries["B_C"] + 0.01, "C"),
        (boundaries["C_D"] - 0.01, "C"),
        (boundaries["C_D"] + 0.01, "D"),
    ]
    for v, expected in bnd_tests:
        res = iso_zone(v, cfg=cfg)
        match = "OK" if res["zone"] == expected else "FAIL"
        print(f"  v={v:.2f} mm/s -> zone {res['zone']}  [{match}]")
