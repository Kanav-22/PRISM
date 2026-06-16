"""
fault_frequencies.py - THE SINGLE SOURCE OF TRUTH for bearing fault frequencies.

Everything that needs a theoretical fault frequency imports it from here; nothing
re-derives these formulas (V1 post-mortem #6). All output is in Hz when the shaft
frequency fr is in Hz.

Symbols (Project Guide section 4.6):
  fr = shaft rotational frequency = RPM / 60   (Hz)
  n  = number of rolling elements (balls)      [config bearing.Nb]
  d  = rolling-element (ball) diameter          [config bearing.Bd]
  Dp = pitch diameter                           [config bearing.Pd]
  B  = contact angle (degrees)                  [config bearing.theta_deg]
  gamma = (d / Dp) * cos(B)

Fundamentals:
  FTF  = (fr / 2) * (1 - gamma)
  BPFO = (n * fr / 2) * (1 - gamma)
  BPFI = (n * fr / 2) * (1 + gamma)
  BSF  = (Dp * fr / (2 * d)) * (1 - gamma^2)     # ball SPIN frequency
  BDF  = (Dp * fr / d)       * (1 - gamma^2)     # ball DEFECT frequency = 2 * BSF

Convention note: the mentor's BSF uses (Dp/d) with no /2 - that is the ball
DEFECT frequency (a ball defect strikes a race twice per ball revolution). We
compute and LABEL both BSF (spin) and BDF (defect) so a detected peak matches
whichever convention a source uses (V1 post-mortem #7).

Sanity relationships (unit-tested): BPFO + BPFI == n * fr ; FTF == BPFO / n.

The engine searches more than fundamentals: harmonics (x1..xN) and characteristic
sidebands (BPFI +/- fr for the rotating inner race; BSF/BDF +/- FTF for the ball).
`fault_lines()` returns the full flat family list used for peak matching.

ASCII-only console output.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from config import load_config


@dataclass(frozen=True)
class BearingGeometry:
    """Bearing geometry. Marked `estimated` until confirmed by serial number."""
    Nb: int           # number of rolling elements
    Bd: float         # ball / rolling-element diameter (mm)
    Pd: float         # pitch diameter (mm)
    theta_deg: float  # contact angle (degrees)
    estimated: bool = True
    part_number: str = "unknown"
    serial: str = "unknown"

    @classmethod
    def from_config(cls, cfg: dict | None = None) -> "BearingGeometry":
        b = (cfg or load_config())["bearing"]
        return cls(
            Nb=int(b["Nb"]), Bd=float(b["Bd"]), Pd=float(b["Pd"]),
            theta_deg=float(b["theta_deg"]), estimated=bool(b.get("estimated", True)),
            part_number=str(b.get("part_number", "unknown")),
            serial=str(b.get("serial", "unknown")),
        )

    @property
    def gamma(self) -> float:
        """gamma = (d / Dp) * cos(B)."""
        return (self.Bd / self.Pd) * math.cos(math.radians(self.theta_deg))


# --- fundamentals --------------------------------------------------------------

def ftf(fr: float, geom: BearingGeometry) -> float:
    return (fr / 2.0) * (1.0 - geom.gamma)


def bpfo(fr: float, geom: BearingGeometry) -> float:
    return (geom.Nb * fr / 2.0) * (1.0 - geom.gamma)


def bpfi(fr: float, geom: BearingGeometry) -> float:
    return (geom.Nb * fr / 2.0) * (1.0 + geom.gamma)


def bsf(fr: float, geom: BearingGeometry) -> float:
    """Ball SPIN frequency (standard, with /2)."""
    g = geom.gamma
    return (geom.Pd * fr / (2.0 * geom.Bd)) * (1.0 - g * g)


def bdf(fr: float, geom: BearingGeometry) -> float:
    """Ball DEFECT frequency = 2 * BSF (mentor's (Dp/d) form)."""
    g = geom.gamma
    return (geom.Pd * fr / geom.Bd) * (1.0 - g * g)


def fundamental_frequencies(fr: float, geom: BearingGeometry | None = None,
                            cfg: dict | None = None) -> dict[str, float]:
    """All five fundamentals (Hz) plus the shaft frequency, keyed by name."""
    geom = geom or BearingGeometry.from_config(cfg)
    return {
        "shaft": fr,
        "FTF": ftf(fr, geom),
        "BPFO": bpfo(fr, geom),
        "BPFI": bpfi(fr, geom),
        "BSF": bsf(fr, geom),
        "BDF": bdf(fr, geom),
    }


# --- families: harmonics + sidebands ------------------------------------------

@dataclass(frozen=True)
class FaultLine:
    """One theoretical spectral line to match a detected peak against."""
    family: str       # 'shaft' | 'BPFO' | 'BPFI' | 'FTF' | 'BSF' | 'BDF'
    label: str        # human label, e.g. 'BPFI x2 +1F'
    hz: float         # frequency in Hz
    order: int        # harmonic order (1..N)
    kind: str         # 'shaft' | 'harmonic' | 'sideband'


def fault_lines(fr: float, geom: BearingGeometry | None = None, *,
                harmonics: int | None = None, sidebands: int | None = None,
                cfg: dict | None = None) -> list[FaultLine]:
    """Flat list of theoretical lines for matching.

    - shaft: 1X, 2X, 3X
    - BPFO/BPFI/FTF/BSF/BDF: harmonics x1..xN
    - sidebands: BPFI*k +/- m*fr (rotating inner race); BSF/BDF*k +/- m*FTF (ball)
    Defaults harmonics/sidebands come from config['physics'].
    """
    cfg = cfg or load_config()
    geom = geom or BearingGeometry.from_config(cfg)
    pcfg = cfg.get("physics", {})
    n_harm = int(harmonics if harmonics is not None else pcfg.get("harmonics", 5))
    n_side = int(sidebands if sidebands is not None else pcfg.get("sidebands", 2))

    funds = fundamental_frequencies(fr, geom)
    ftf_hz = funds["FTF"]
    lines: list[FaultLine] = []

    # shaft 1X/2X/3X
    for k in range(1, 4):
        lines.append(FaultLine("shaft", f"{k}X", fr * k, k, "shaft"))

    # bearing fundamentals: harmonics
    for fam in ("BPFO", "BPFI", "FTF", "BSF", "BDF"):
        base = funds[fam]
        if base <= 0:
            continue
        for k in range(1, n_harm + 1):
            lines.append(FaultLine(fam, f"{fam} x{k}", base * k, k, "harmonic"))

    # sidebands: inner race modulated by shaft (BPFI +/- fr)
    for k in range(1, n_harm + 1):
        center = funds["BPFI"] * k
        for m in range(1, n_side + 1):
            for sign, tag in ((+1, f"+{m}F"), (-1, f"-{m}F")):
                hz = center + sign * m * fr
                if hz > 0:
                    lines.append(FaultLine("BPFI", f"BPFI x{k} {tag}", hz, k, "sideband"))

    # sidebands: ball modulated by cage (BSF/BDF +/- FTF)
    for fam in ("BSF", "BDF"):
        for k in range(1, n_harm + 1):
            center = funds[fam] * k
            for m in range(1, n_side + 1):
                for sign, tag in ((+1, f"+{m}C"), (-1, f"-{m}C")):
                    hz = center + sign * m * ftf_hz
                    if hz > 0:
                        lines.append(FaultLine(fam, f"{fam} x{k} {tag}", hz, k, "sideband"))

    return lines


def fr_from_rpm(rpm: float) -> float:
    """Shaft frequency (Hz) from RPM."""
    return rpm / 60.0


if __name__ == "__main__":
    cfg = load_config()
    geom = BearingGeometry.from_config(cfg)
    fr = fr_from_rpm(cfg["shaft"]["rpm"])
    print(f"[fault_freq] geometry: Nb={geom.Nb} Bd={geom.Bd} Pd={geom.Pd} "
          f"theta={geom.theta_deg}deg estimated={geom.estimated} gamma={geom.gamma:.4f}")
    print(f"[fault_freq] fr = {fr:.3f} Hz ({cfg['shaft']['rpm']} rpm)")
    for name, hz in fundamental_frequencies(fr, geom).items():
        print(f"[fault_freq]   {name:5s} = {hz:8.3f} Hz")
    s_bpfo, s_bpfi = bpfo(fr, geom), bpfi(fr, geom)
    print(f"[fault_freq] sanity: BPFO+BPFI={s_bpfo + s_bpfi:.3f} vs n*fr="
          f"{geom.Nb * fr:.3f} ; FTF={ftf(fr, geom):.3f} vs BPFO/n={s_bpfo / geom.Nb:.3f}")
    print(f"[fault_freq] BDF/BSF = {bdf(fr, geom) / bsf(fr, geom):.3f} (should be 2.000)")
    print(f"[fault_freq] {len(fault_lines(fr, geom))} theoretical lines generated")
