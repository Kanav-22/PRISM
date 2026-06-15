"""
diagnose.py - the PHYSICS ORCHESTRATOR (Project Guide section 5).

Pulls together the single source of truth and the three independently-built
analysis modules into one structured diagnostic report:

  ingestion.oros_loader / resample   -> channels at source_fs, acc at model_fs
  spectrum                           -> shaft-speed (1X), FFT, Hilbert envelope, peaks
  fault_frequencies                  -> theoretical fault lines (BPFO/BPFI/FTF/BSF/BDF
                                        + harmonics + sidebands)   [SINGLE SOURCE]
  orbit (dis1/dis2)                  -> imbalance / misalignment
  iso_levels (vel)                   -> ISO 20816 severity zone

Physics is GROUND TRUTH: the report this produces is both a live diagnosis AND the
label each session gets by hand. A bearing fault is only flagged when its
fundamental AND a harmonic match detected peaks within tolerance (harmonic-series
confirmation), to avoid flagging coincidental noise. All thresholds are config-driven.

ASCII-only console output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from config import load_config
from ingestion.oros_loader import ascii_safe, load_oros
from ingestion.resample import resample_signal
from physics import fault_frequencies as ff
from physics import cepstrum, iso_levels, kurtogram, orbit, spectral_kurtosis, spectrum

# Which bearing-fault family maps to which health class (config classes.names).
_FAMILY_TO_CLASS = {
    "BPFO": "outer_race",
    "BPFI": "inner_race",
    "BSF": "ball_fault",
    "BDF": "ball_fault",
    "FTF": "cage",          # not one of the 4 trained classes; reported as a finding
}


@dataclass
class Diagnosis:
    """Structured diagnostic report (also the by-hand label for a session)."""
    source_file: str
    fs_source: float
    model_fs: float
    duration_s: float
    n_samples: int
    shaft: dict                                  # {fr_hz, rpm, source, fr_est_hz}
    geometry: dict                               # bearing geometry (+ estimated flag)
    matches: list = field(default_factory=list)  # matched theoretical lines
    fault_families: dict = field(default_factory=dict)
    spectrum_peaks: list = field(default_factory=list)
    envelope_peaks: list = field(default_factory=list)
    orbit: dict | None = None
    iso: dict | None = None
    kurtogram: dict | None = None          # optimal demodulation band (advanced)
    cepstrum: dict | None = None           # rahmonic series found (advanced)
    spectral_kurtosis: dict | None = None  # impulsive frequency bands (advanced)
    health_index: float = 100.0
    severity: str = "healthy"
    verdict: str = "healthy"
    findings: list = field(default_factory=list)
    summary: str = ""


# --- matching ------------------------------------------------------------------

def match_peaks(peaks: list[dict], lines: list[ff.FaultLine],
                tol_pct: float, comb_fr_hz: float | None = None) -> list[dict]:
    """For each theoretical line, find the strongest detected peak within tol_pct.

    comb_fr_hz (shaft-comb precedence): when set, a peak that lies CLOSER to an
    exact integer multiple of the measured shaft speed than to the theoretical
    line is claimed by the shaft harmonic comb and does not match. Needed because
    the confirmed SKF 6203 orders all sit within the tolerance of an integer
    harmonic (BPFO 3.053x vs 3X, BSF/BDF ~0.31% from 2X/4X), so a
    misalignment/looseness comb would otherwise fake a bearing fault.

    Returns one match dict per matched line:
      {family, label, kind, order, theoretical_hz, peak_hz, deviation_pct, amp}
    """
    matches: list[dict] = []
    for line in lines:
        tol_hz = line.hz * tol_pct / 100.0
        best = None
        for pk in peaks:
            if abs(pk["hz"] - line.hz) <= tol_hz:
                if comb_fr_hz is not None and comb_fr_hz > 0:
                    n = round(pk["hz"] / comb_fr_hz)
                    if (n >= 1 and abs(pk["hz"] - n * comb_fr_hz)
                            < abs(pk["hz"] - line.hz)):
                        continue   # shaft comb claims this peak
                if best is None or pk["amp"] > best["amp"]:
                    best = pk
        if best is not None:
            matches.append({
                "family": line.family, "label": line.label, "kind": line.kind,
                "order": line.order, "theoretical_hz": line.hz,
                "peak_hz": best["hz"],
                "deviation_pct": 100.0 * (best["hz"] - line.hz) / line.hz,
                "amp": best["amp"],
            })
    return matches


def envelope_evidence(acc, fs, bearing_lines, *, cfg, comb_fr_hz=None,
                      kurtogram_band=None) -> dict:
    """Evaluate candidate demodulation bands and return the one with the
    strongest CONFIRMED bearing evidence (deepest confirmed modulation).

    Candidates: the config envelope_band_hz (always) and, when provided, the
    kurtogram optimal band. Neither band wins universally - the ZHT1 rig's
    impact resonance sits at 10.7-21 kHz (above the fixed band), while CWRU's
    sits at ~3-4 kHz and its upsampled spectrum is empty where the kurtogram
    picks spurious narrow bands. The modulation-depth gate makes selection
    safe: a noise band confirms nothing, so it cannot win spuriously. Ties go
    to the config band (the verified default).

    Returns {band_name, band_hz, efreqs, eamp, env_mean, peaks, matches,
    families, score}.
    """
    pcfg = cfg["physics"]
    tol = float(pcfg["match_tolerance_pct"])
    min_depth = float(pcfg["envelope_min_mod_depth_pct"])
    candidates = [("config", None)]
    if kurtogram_band is not None:
        candidates.append(("kurtogram", kurtogram_band))

    best = None
    for name, band in candidates:
        ef, ea, mean = spectrum.envelope_spectrum(acc, fs, band_hz=band,
                                                  cfg=cfg, with_mean=True)
        pk = spectrum.detect_peaks(ef, ea, cfg=cfg)
        m = match_peaks(pk, bearing_lines, tol, comb_fr_hz=comb_fr_hz)
        fams = _confirm_families(m, env_mean=mean, min_depth_pct=min_depth)
        score = max((d["mod_depth_pct"] for d in fams.values()
                     if d.get("confirmed")), default=0.0)
        cand = {"band_name": name, "band_hz": band, "efreqs": ef, "eamp": ea,
                "env_mean": mean, "peaks": pk, "matches": m,
                "families": fams, "score": score}
        if best is None or score > best["score"]:
            best = cand
    return best


def _confirm_families(matches: list[dict], env_mean: float | None = None,
                      min_depth_pct: float | None = None) -> dict:
    """Aggregate matches per bearing family and decide if each is confirmed.

    A bearing family is CONFIRMED when its fundamental (order 1) AND at least one
    higher harmonic are matched (harmonic-series confirmation), which rejects
    coincidental single-peak hits.

    Modulation-depth gate (env_mean + min_depth_pct): genuine bearing impacts
    modulate the demodulation-band envelope deeply (zht1_2026 hits: 20-54% of
    the mean envelope level); noise ripples inside a quiet kurtogram band do
    not (observed false positives: 8.5-9.1%). A family whose strongest matched
    peak is below min_depth_pct of the mean envelope level is NOT confirmed.
    """
    families: dict[str, dict] = {}
    for m in matches:
        fam = m["family"]
        if fam == "shaft":
            continue
        fam_d = families.setdefault(fam, {"orders": set(), "max_amp": 0.0,
                                          "n_sidebands": 0, "lines": []})
        if m["kind"] == "harmonic":
            fam_d["orders"].add(m["order"])
        elif m["kind"] == "sideband":
            fam_d["n_sidebands"] += 1
        fam_d["max_amp"] = max(fam_d["max_amp"], m["amp"])
        fam_d["lines"].append(m["label"])
    for fam_d in families.values():
        orders = fam_d["orders"]
        fam_d["confirmed"] = (1 in orders and len(orders) >= 2)
        fam_d["orders"] = sorted(orders)
        if env_mean is not None and env_mean > 0:
            fam_d["mod_depth_pct"] = 100.0 * fam_d["max_amp"] / env_mean
            if (min_depth_pct is not None
                    and fam_d["mod_depth_pct"] < min_depth_pct):
                fam_d["confirmed"] = False
    return families


# --- health / verdict ----------------------------------------------------------

def _severity_from_health(hi: float, cfg: dict) -> str:
    t = cfg["thresholds"]["health_index"]
    if hi >= t["healthy_min"]:
        return "healthy"
    if hi >= t["watch_min"]:
        return "watch"
    if hi >= t["warning_min"]:
        return "warning"
    return "critical"


def _assess(families: dict, orbit_res: dict | None, iso_res: dict | None,
            cfg: dict) -> tuple[float, str, list[str]]:
    """Compute health index (0-100), verdict (class), and ranked findings."""
    hi = 100.0
    findings: list[str] = []

    # confirmed bearing faults -> pick the dominant by amplitude
    confirmed = {f: d for f, d in families.items() if d.get("confirmed")}
    verdict = "healthy"
    if confirmed:
        dom = max(confirmed.items(), key=lambda kv: kv[1]["max_amp"])
        fam = dom[0]
        verdict = _FAMILY_TO_CLASS.get(fam, "bearing_fault")
        hi -= 30.0  # a confirmed bearing fault is significant
        for fam, d in sorted(confirmed.items(), key=lambda kv: -kv[1]["max_amp"]):
            findings.append(
                f"bearing fault {fam} ({_FAMILY_TO_CLASS.get(fam, '?')}): "
                f"harmonics {d['orders']}, {d['n_sidebands']} sideband(s) matched"
            )

    # ISO zone penalty
    if iso_res is not None:
        zone = iso_res["zone"]
        hi -= {"A": 0.0, "B": 10.0, "C": 35.0, "D": 60.0}.get(zone, 0.0)
        findings.append(f"ISO 20816 zone {zone}: {iso_res['v_rms_mm_s']:.2f} mm/s RMS "
                        f"- {iso_res['description']}")

    # orbit findings
    if orbit_res is not None:
        for f in orbit_res["findings"]:
            if f["severity"] != "none":
                hi -= 10.0
                findings.append(f"shaft {f['name']}: {f['note']}")

    hi = float(max(0.0, min(100.0, hi)))
    return hi, verdict, findings


# --- channel guard (Bug 4.8 fix) -------------------------------------------------

def _norm_unit(u: str) -> str:
    """Normalize a unit string for comparison: ascii-safe ('m/s2' squared char
    -> 'm/s^2'), trimmed, lowercase."""
    return ascii_safe(str(u)).strip().lower()


def _verify_channels(rec, cfg: dict) -> None:
    """Bug 4.8 fix: never trust that a routed channel is what config expects.

    Every channel diagnose consumes (routing model / iso / physics) must be
    present in the file header AND carry the unit declared for it in config
    source.channels. On any mismatch this FAILS LOUDLY with the file's actual
    header names and units, instead of silently skipping an analysis stage or
    feeding the wrong physical quantity into it.

    Channels routed 'ignore' are not checked. If a rig legitimately lacks a
    stage's sensors, remove the names from config routing (the guard only
    requires what routing declares) - that is a deliberate config decision,
    not a silent fallback.
    """
    routing = cfg["routing"]
    expected_units = {c["name"].lower(): str(c["unit"])
                      for c in cfg["source"]["channels"]}
    needed = [n for role in ("model", "iso", "physics")
              for n in routing.get(role, [])]
    actual_names = [ascii_safe(n) for n in rec.channel_names]
    actual_units = [ascii_safe(u) for u in rec.units]
    lower = [n.lower() for n in rec.channel_names]

    problems: list[str] = []
    for name in needed:
        if name.lower() not in lower:
            problems.append(f"channel '{name}' missing from file header")
            continue
        exp = expected_units.get(name.lower())
        if exp is None:
            problems.append(f"channel '{name}' is routed but not declared in "
                            "config source.channels")
            continue
        i = lower.index(name.lower())
        if _norm_unit(rec.units[i]) != _norm_unit(exp):
            problems.append(f"channel '{name}' unit mismatch: file says "
                            f"'{actual_units[i]}', config expects "
                            f"'{ascii_safe(exp)}'")
    if problems:
        raise ValueError(
            f"channel guard failed for {Path(rec.source).name}: "
            + "; ".join(problems)
            + f". Actual header names={actual_names} units={actual_units}")


# --- orchestrator --------------------------------------------------------------

def _get_channel(rec, names: list[str]) -> np.ndarray | None:
    for n in names:
        try:
            return rec.channel(n)
        except KeyError:
            continue
    return None


def diagnose(filepath: str | Path, *, manual_rpm: float | None = None,
             cfg: dict | None = None, verbose: bool = False) -> Diagnosis:
    """Run the full physics diagnosis on one OROS recording."""
    cfg = cfg or load_config()
    rec = load_oros(filepath, verbose=verbose)
    _verify_channels(rec, cfg)   # Bug 4.8 fix: fail loudly on name/unit mismatch

    model_fs = float(cfg["resample"]["model_fs"])
    routing = cfg["routing"]
    pcfg = cfg["physics"]
    tol = float(pcfg["match_tolerance_pct"])

    # --- acc -> model_fs, shaft speed, spectra, peaks ---
    acc = _get_channel(rec, routing.get("model", ["acc"]))
    if acc is None:
        raise ValueError("no model channel (acc) found in recording")
    acc_rs = resample_signal(acc, rec.fs, model_fs, verbose=verbose)

    fr_hz, fr_source = spectrum.resolve_shaft_hz(
        cfg=cfg, signal=acc_rs, fs=model_fs, manual_rpm=manual_rpm)
    # 1X cross-check (Bug 3.7 fix): with a known rpm, search rpm/60 +/- the
    # configured relative window so the estimate works across the whole
    # 300-3000 rpm sweep; only auto_1x falls back to the global band.
    expected = fr_hz if fr_source.startswith("manual") else None
    fr_est = spectrum.estimate_shaft_hz(acc_rs, model_fs,
                                        expected_hz=expected, cfg=cfg)

    freqs, amp = spectrum.compute_spectrum(acc_rs, model_fs)
    base_peaks = spectrum.detect_peaks(freqs, amp, cfg=cfg)

    # --- advanced demodulation-band analysis (kurtogram / cepstrum / SK) ---
    adv = pcfg.get("advanced", {})
    kg_res = cep_res = sk_res = None
    kg_band = None
    if adv.get("enabled", False):
        kg = kurtogram.fast_kurtogram(acc_rs, model_fs, cfg=cfg)
        kg_res = {"optimal": kg["optimal"], "max_level": kg["max_level"]}
        q, cq = cepstrum.real_cepstrum(acc_rs, model_fs, cfg=cfg)
        cep_res = {"series": cepstrum.detect_rahmonics(q, cq, cfg=cfg)[:5]}
        skf, skv = spectral_kurtosis.spectral_kurtosis(acc_rs, model_fs, cfg=cfg)
        sk_res = {"bands": spectral_kurtosis.impulsive_bands(skf, skv, cfg=cfg)[:5],
                  "threshold": float(pcfg["spectral_kurtosis"]["threshold"])}
        if adv.get("use_kurtogram_band", False):
            opt = kg["optimal"]
            kg_band = [max(opt["low_hz"], 1.0), opt["high_hz"]]

    geom = ff.BearingGeometry.from_config(cfg)
    lines = ff.fault_lines(fr_hz, geom, cfg=cfg)
    shaft_lines = [l for l in lines if l.family == "shaft"]
    bearing_lines = [l for l in lines if l.family != "shaft"]

    # shaft tones matched on baseband; bearing tones matched on the envelope.
    # Bearing matching uses shaft-comb precedence (config): the measured 1X
    # (fr_est, falls back to fr_hz) anchors the integer comb. The demodulation
    # band is chosen by envelope_evidence (config band vs kurtogram band,
    # strongest CONFIRMED evidence wins; ties -> config band).
    comb_fr = None
    if bool(pcfg.get("shaft_comb_precedence", False)):
        comb_fr = fr_est if (fr_est is not None and fr_est > 0) else fr_hz
    ev = envelope_evidence(acc_rs, model_fs, bearing_lines, cfg=cfg,
                           comb_fr_hz=comb_fr, kurtogram_band=kg_band)
    efreqs, eamp, env_peaks = ev["efreqs"], ev["eamp"], ev["peaks"]
    matches = match_peaks(base_peaks, shaft_lines, tol)
    matches += ev["matches"]
    families = ev["families"]
    if kg_res is not None:
        kg_res["envelope_band_used"] = ev["band_name"]

    # --- orbit (dis1/dis2) and ISO (vel), at source fs ---
    phys_names = routing.get("physics", ["dis1", "dis2"])
    dis1 = _get_channel(rec, phys_names[:1]) if phys_names else None
    dis2 = _get_channel(rec, phys_names[1:2]) if len(phys_names) > 1 else None
    orbit_res = (orbit.analyze_orbit(dis1, dis2, rec.fs, fr_hz, cfg=cfg)
                 if dis1 is not None and dis2 is not None else None)

    vel = _get_channel(rec, routing.get("iso", ["vel"]))
    iso_res = (iso_levels.assess_iso(vel, fs=rec.fs, cfg=cfg)
               if vel is not None else None)

    hi, verdict, findings = _assess(families, orbit_res, iso_res, cfg)
    severity = _severity_from_health(hi, cfg)

    summary = _plain_summary(verdict, severity, hi, fr_hz, fr_source, iso_res)

    return Diagnosis(
        source_file=str(filepath), fs_source=rec.fs, model_fs=model_fs,
        duration_s=rec.duration_s, n_samples=rec.n_samples,
        shaft={"fr_hz": fr_hz, "rpm": fr_hz * 60.0, "source": fr_source,
               "fr_est_hz": fr_est},
        geometry={"Nb": geom.Nb, "Bd": geom.Bd, "Pd": geom.Pd,
                  "theta_deg": geom.theta_deg, "estimated": geom.estimated,
                  "part_number": cfg["bearing"].get("part_number")},
        matches=matches, fault_families=families,
        spectrum_peaks=base_peaks[:10], envelope_peaks=env_peaks[:10],
        orbit=orbit_res, iso=iso_res,
        kurtogram=kg_res, cepstrum=cep_res, spectral_kurtosis=sk_res,
        health_index=hi, severity=severity, verdict=verdict, findings=findings,
        summary=summary,
    )


def _plain_summary(verdict, severity, hi, fr_hz, fr_source, iso_res) -> str:
    rpm = fr_hz * 60.0
    if verdict == "healthy":
        head = (f"Bearing healthy - no fault frequencies confirmed above threshold. "
                f"Shaft {rpm:.0f} rpm ({fr_hz:.2f} Hz, {fr_source}).")
    else:
        head = (f"Bearing fault: {verdict}. Shaft {rpm:.0f} rpm ({fr_hz:.2f} Hz, {fr_source}).")
    head += f" Overall machine state: {severity} (health index {hi:.0f}/100)."
    if iso_res is not None:
        head += (f" ISO 20816 zone {iso_res['zone']} "
                 f"({iso_res['v_rms_mm_s']:.1f} mm/s, {iso_res['method']}).")
    return head


# --- human-readable report -----------------------------------------------------

def print_report(d: Diagnosis) -> None:
    print("=" * 70)
    print("PRISM_BEST physics diagnosis")
    print("=" * 70)
    print(f"file        : {Path(d.source_file).name}")
    print(f"duration    : {d.duration_s:.2f} s  ({d.n_samples:,} samples @ "
          f"{d.fs_source:.0f} Hz -> model {d.model_fs:.0f} Hz)")
    print(f"shaft       : {d.shaft['rpm']:.0f} rpm  ({d.shaft['fr_hz']:.3f} Hz, "
          f"{d.shaft['source']}); 1X estimate {d.shaft['fr_est_hz']:.3f} Hz")
    g = d.geometry
    print(f"bearing     : Nb={g['Nb']} Bd={g['Bd']} Pd={g['Pd']} "
          f"theta={g['theta_deg']}deg  ESTIMATED={g['estimated']}")
    print(f"\nBEARING     : {d.verdict.upper()}   (physics bearing verdict / model label)")
    print(f"OVERALL     : severity={d.severity}   health_index={d.health_index:.0f}/100"
          f"   (bearing + shaft + ISO)")
    print(f"summary     : {d.summary}")

    print("\nshaft / baseband peaks (top):")
    for p in d.spectrum_peaks[:6]:
        print(f"  {p['hz']:8.2f} Hz  amp={p['amp']:.4g}")
    print("envelope peaks (top, bearing band):")
    for p in d.envelope_peaks[:6]:
        print(f"  {p['hz']:8.2f} Hz  amp={p['amp']:.4g}")

    if d.kurtogram is not None:
        o = d.kurtogram["optimal"]
        print(f"\nkurtogram   : optimal band {o['low_hz']:.0f}-{o['high_hz']:.0f} Hz "
              f"(level {o['level']:.2f}, envelope kurtosis {o['kurtosis']:.2f})")
    if d.cepstrum is not None:
        conf = [s for s in d.cepstrum["series"] if s["confirmed"]]
        if conf:
            print("cepstrum    : confirmed rahmonic series:")
            for s in conf[:3]:
                print(f"  {s['frequency_hz']:8.2f} Hz  (quefrency "
                      f"{1000.0 * s['quefrency_s']:.2f} ms, "
                      f"rahmonics {s['rahmonic_orders']})")
        else:
            print("cepstrum    : no confirmed rahmonic series")
    if d.spectral_kurtosis is not None:
        bands = d.spectral_kurtosis["bands"]
        thr = d.spectral_kurtosis["threshold"]
        if bands:
            print(f"spectral SK : impulsive band(s) above threshold {thr}:")
            for b in bands[:3]:
                print(f"  {b['low_hz']:8.0f} - {b['high_hz']:.0f} Hz  "
                      f"max_sk={b['max_sk']:.2f}")
        else:
            print(f"spectral SK : no impulsive bands above threshold {thr}")

    print("\nmatched theoretical lines:")
    if not d.matches:
        print("  (none within tolerance)")
    for m in sorted(d.matches, key=lambda x: -x["amp"])[:12]:
        print(f"  {ascii_safe(m['label']):16s} th={m['theoretical_hz']:8.2f} "
              f"pk={m['peak_hz']:8.2f} Hz  dev={m['deviation_pct']:+5.2f}%  "
              f"amp={m['amp']:.4g}")

    print("\nfault families:")
    for fam, fd in d.fault_families.items():
        depth = (f"  mod_depth={fd['mod_depth_pct']:.1f}%"
                 if "mod_depth_pct" in fd else "")
        print(f"  {fam:5s} confirmed={fd['confirmed']}  harmonics={fd['orders']}  "
              f"sidebands={fd['n_sidebands']}  max_amp={fd['max_amp']:.4g}{depth}")

    if d.iso is not None:
        print(f"\nISO 20816   : zone {d.iso['zone']}  "
              f"{d.iso['v_rms_mm_s']:.3f} mm/s RMS - {d.iso['description']}")
    if d.orbit is not None:
        print("orbit       :")
        print(f"  1X dominance={d.orbit['one_x_dominance']:.2f}  "
              f"2X/1X={d.orbit['ratio_2x_1x']:.2f}  pp_ratio={d.orbit['pp_ratio']:.2f}")
        for f in d.orbit["findings"]:
            print(f"  [{f['severity'].upper():8s}] {f['name']}")

    print("\nfindings (ranked):")
    if not d.findings:
        print("  (none)")
    for i, f in enumerate(d.findings, 1):
        print(f"  {i}. {ascii_safe(f)}")
    print("=" * 70)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        path = sys.argv[1]
        # rpm resolution mirrors the lab pipeline (api/main.py:_resolve_rpm):
        # explicit CLI arg wins; else parse the speed from the filename; else
        # fall back to config shaft.rpm (the placeholder-sample default) with a
        # loud warning so a dev run never silently diagnoses at the wrong speed.
        rpm = float(sys.argv[2]) if len(sys.argv) > 2 else None
        if rpm is None:
            from ingestion.manifest import rpm_from_filename
            rpm = rpm_from_filename(Path(path).name)
            if rpm is None:
                cfg_rpm = float(load_config()["shaft"]["rpm"])
                print(f"[warn] no rpm given and none parsed from filename; "
                      f"falling back to config shaft.rpm={cfg_rpm:.0f}. "
                      f"Pass an rpm or encode it in the filename (e.g. _1800r_).")
            else:
                print(f"[info] rpm {rpm:.0f} parsed from filename.")
        print_report(diagnose(path, manual_rpm=rpm))
    else:
        print("usage: python -m physics.diagnose <recording.txt> [manual_rpm]")
