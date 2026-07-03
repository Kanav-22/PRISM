"""
report.py - build the web-facing diagnosis report (the frontend's data contract).

Runs the physics engine on a recording and assembles a single JSON-able dict the
website consumes: verdict/severity/health, ISO zone, matched fault lines, an
operator-friendly summary, the RAG advice, and DOWNSAMPLED chart arrays
(spectrum / envelope-with-fault-lines / orbit) sized for the browser.

This is the stable contract the frontend (and the agent-built JS modules) target.
ASCII-only console output.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.signal import spectrogram as _scipy_spectrogram

from api.service import _jsonable
from config import load_config, resolve_path
from ingestion.oros_loader import load_oros
from ingestion.resample import resample_signal
from physics import fault_frequencies as ff
from physics.cepstrum import real_cepstrum
from physics.diagnose import diagnose
from physics.spectral_kurtosis import spectral_kurtosis
from physics.spectrum import compute_spectrum, envelope_spectrum
from rag.advisor import advise, diagnosis_from_physics

_BADGE = {"healthy": "NORMAL", "watch": "MONITORING",
          "warning": "WARNING", "critical": "CRITICAL"}
_COLOR = {"healthy": "ok", "watch": "watch", "warning": "warn", "critical": "crit"}


def _downsample(freqs, amp, *, fmax, n=1200):
    freqs = np.asarray(freqs); amp = np.asarray(amp)
    mask = freqs <= fmax
    freqs, amp = freqs[mask], amp[mask]
    if len(freqs) > n:
        idx = np.linspace(0, len(freqs) - 1, n).astype(int)
        freqs, amp = freqs[idx], amp[idx]
    return freqs.round(3).tolist(), amp.round(6).tolist()


# --- advanced instrument charts (Workbench) ---------------------------------
# These feed the Workbench panels (spectrogram / spectral-kurtosis /
# cepstrum / attribution) but from LIVE data. All are physics-derived (no model);
# each is computed resiliently by the caller (a failure drops that one panel to
# null, exactly like orbit). Sizes are kept browser-small via index downsampling.

def _ds_curve(x, y, n=800):
    """Downsample a 1-D curve to <= n points (index sampling)."""
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    if x.size > n:
        idx = np.linspace(0, x.size - 1, n).astype(int)
        x, y = x[idx], y[idx]
    return x, y


def _lab_spectrogram(acc, fs, *, fmax=16000.0, nf=64, nt=96):
    """STFT magnitude -> {f, t, z}; z[freqIdx][timeIdx] log-scaled to 0..1, freq
    capped at fmax, downsampled to a browser-sized nf x nt grid (matches the
    PrismCharts.spectrogram contract: f ascending, z rows = freq, cols = time)."""
    f, t, Sxx = _scipy_spectrogram(acc, fs=fs, nperseg=1024, noverlap=512,
                                   scaling="spectrum")
    mask = f <= fmax
    f, Sxx = f[mask], Sxx[mask]
    if f.size < 2 or Sxx.shape[1] < 2:
        return None
    Z = np.log1p(Sxx)
    fi = np.linspace(0, f.size - 1, min(nf, f.size)).astype(int)
    ti = np.linspace(0, Z.shape[1] - 1, min(nt, Z.shape[1])).astype(int)
    f2, t2 = f[fi], t[ti]
    Z = Z[np.ix_(fi, ti)]
    lo, hi = float(Z.min()), float(Z.max())
    Z = (Z - lo) / (hi - lo) if hi > lo else np.zeros_like(Z)
    return {"f": f2.round(1).tolist(), "t": t2.round(4).tolist(),
            "z": Z.round(4).tolist()}


def _lab_sk(acc, fs, cfg):
    """Spectral kurtosis SK(f) -> {f, a} (raw excess; the chart marks SK > 1)."""
    f, sk = spectral_kurtosis(acc, fs, cfg=cfg)
    f, sk = _ds_curve(f, sk)
    return {"f": f.round(2).tolist(), "a": sk.round(4).tolist()}


def _lab_cepstrum(acc, fs, cfg):
    """Real cepstrum -> {q (ms), a}, plotted from min_quefrency_s up.

    The q->0 region carries a huge spike from the smooth spectral envelope
    (the structural transfer path) -- ~300x the rahmonic structure -- which
    flattens the whole curve when auto-scaled. We drop the low-quefrency region
    (same window detect_rahmonics searches) so the rahmonic peaks are visible."""
    q, c = real_cepstrum(acc, fs, cfg=cfg)
    qmin = float(cfg["physics"]["cepstrum"]["min_quefrency_s"])
    mask = q >= qmin
    if mask.any():
        q, c = q[mask], c[mask]
    q, c = _ds_curve(q, c)
    return {"q": (q * 1000.0).round(4).tolist(), "a": c.round(6).tolist()}


def _lab_waveform(acc, fs, fr, wc):
    """Raw time-domain trace -> {y, fs, dur_ms}. A short window (a few shaft
    revolutions) at model_fs keeps periodic impacts visible; index-downsampled
    to a browser-small length. Amplitude is left in signal units (the chart
    normalises). Resilient like the other lab charts (caller drops to null)."""
    cyc = float(wc.get("waveform_cycles", 8.0))
    npts = int(wc.get("waveform_points", 1200))
    x = np.asarray(acc, dtype=float)
    if x.size < 2:
        return None
    win = x.size
    if fr and fr > 0:
        win = int(min(x.size, max(1.0, cyc) * fs / fr))
    win = max(2, min(x.size, win))
    seg = x[:win]
    if seg.size > npts:
        idx = np.linspace(0, seg.size - 1, npts).astype(int)
        seg = seg[idx]
    dur_ms = win / float(fs) * 1000.0 if fs > 0 else 0.0
    return {"y": seg.round(6).tolist(), "fs": float(fs), "dur_ms": round(dur_ms, 2)}


def _lab_emd(acc, fs, cfg):
    """EEMD intrinsic mode functions -> stacked IMF traces + per-IMF features.

    Returns {method, ensembles, fs, t (ms), imfs:[{label,y,energy_frac,kurtosis,
    freq_hz,selected}], selected}. A centered window at full fs is decomposed so
    the high-frequency impact content EMD must isolate survives; the most
    impulsive (highest-kurtosis) IMF is flagged as the fault-carrier candidate.
    Resilient like the other lab charts -- the caller drops it to null on error."""
    from physics.emd import eemd, imf_features
    ec = cfg.get("physics", {}).get("emd", {}) or {}
    seg = int(ec.get("segment", 4096))
    show = int(ec.get("display_imfs", 5))
    x = np.asarray(acc, dtype=float)
    if x.size > seg:
        start = (x.size - seg) // 2            # centered window
        x = x[start:start + seg]
    imfs, _res = eemd(x, fs, cfg=cfg)
    if imfs.shape[0] == 0:
        return None
    feats = imf_features(imfs, fs)
    sel = max(range(len(feats)), key=lambda i: feats[i]["kurtosis"])  # carrier candidate
    keep = min(show, imfs.shape[0])
    n = imfs.shape[1]
    idx = np.linspace(0, n - 1, min(n, 512)).astype(int)
    t_ms = idx / float(fs) * 1000.0
    out_imfs = []
    for i in range(keep):
        f = feats[i]
        out_imfs.append({
            "label": "IMF%d" % (i + 1),
            "y": np.asarray(imfs[i])[idx].round(5).tolist(),
            "energy_frac": round(f["energy_frac"], 4),
            "kurtosis": round(f["kurtosis"], 3),
            "freq_hz": round(f["freq_hz"], 1),
            "selected": (i == sel),
        })
    return {
        "method": "EEMD",
        "ensembles": int(ec.get("ensembles", 24)),
        "fs": float(fs),
        "t": t_ms.round(4).tolist(),
        "imfs": out_imfs,
        "selected": (sel + 1) if sel < keep else None,
    }


def _lab_attribution(env_f, env_a, fr, geom, cfg):
    """Envelope-band energy share per fault family -> 0..1 fractions over
    {shaft, FTF, BPFO, BPFI, BSF}, summing to ~1. Physics-derived (occlusion-
    style): sums envelope energy within the match tolerance of each family's
    first three harmonics, from the single fault-frequency source."""
    env_f = np.asarray(env_f, dtype=float); env_a = np.asarray(env_a, dtype=float)
    tol = float(cfg["physics"]["match_tolerance_pct"]) / 100.0
    fams = ("shaft", "FTF", "BPFO", "BPFI", "BSF")
    fund: dict[str, float] = {}
    for l in ff.fault_lines(fr, geom, cfg=cfg):
        if l.order == 1 and l.family in fams:
            fund.setdefault(l.family, l.hz)
    shares = {k: 0.0 for k in fams}
    for fam, hz in fund.items():
        for h in (1, 2, 3):
            c = hz * h
            band = np.abs(env_f - c) <= (c * tol)
            if band.any():
                shares[fam] += float(env_a[band].sum())
    total = sum(shares.values())
    if total <= 0:
        return {k: 0.0 for k in fams}
    return {k: round(shares[k] / total, 4) for k in fams}


def _severity_detail(d, acc, sk_chart) -> dict:
    """Signal-processing severity indicators (shown by the UI only when a bearing
    fault is confirmed). All physics-grounded: crest factor + kurtosis are classic
    impulsiveness markers of bearing damage, SK peak marks the impulsive band,
    modulation depth is the strength of the confirmed fault's envelope comb, and
    ISO 20816 / health index give the standardized overall severity."""
    a = np.asarray(acc, dtype=float)
    rms = float(np.sqrt(np.mean(a * a))) if a.size else 0.0
    peak = float(np.max(np.abs(a))) if a.size else 0.0
    crest = round(peak / rms, 2) if rms > 0 else None
    m = a - a.mean() if a.size else a
    var = float(np.mean(m * m)) if a.size else 0.0
    kurt = round(float(np.mean(m ** 4) / (var * var)) - 3.0, 2) if var > 0 else None
    sk_peak = round(max(sk_chart["a"]), 2) if (sk_chart and sk_chart.get("a")) else None
    # leading CONFIRMED bearing family + its modulation depth
    lead, mod, best = None, None, -1.0
    for k, v in (d.fault_families or {}).items():
        if isinstance(v, dict) and v.get("confirmed") and k in ("BPFO", "BPFI", "BSF", "BDF", "FTF"):
            md = float(v.get("mod_depth_pct") or 0.0)
            if md > best:
                best, lead, mod = md, k, round(md, 1)
    iso = d.iso or {}
    return {
        "level": d.severity, "health_index": d.health_index,
        "iso_zone": iso.get("zone"), "v_rms_mm_s": iso.get("v_rms_mm_s"),
        "crest_factor": crest, "kurtosis": kurt, "sk_peak": sk_peak,
        "confirmed_family": lead, "modulation_depth_pct": mod,
    }


def _fuse_experts(acc, model_fs, d, cfg) -> dict:
    """Run the three experts on the (already resampled) accelerometer and fuse
    them. The signal is reused so this adds no extra file IO; the model expert is
    cached. Returns the fusion dict (verdict/weights/experts/dissent) for the UI."""
    from intelligence.experts import ExpertInput, run_experts
    from intelligence.fusion import fuse
    rpm = float(d.shaft["rpm"])
    inp = ExpertInput(signal=np.asarray(acc, dtype=float), fs=float(model_fs),
                      rpm=rpm, cfg=cfg)
    results = run_experts(inp)
    return fuse(results, rpm=rpm, iso=d.iso, cfg=cfg)


def _operator_summary(d) -> dict:
    sev = d.severity
    v = d.verdict
    if v != "healthy":
        state = f"Bearing fault detected: {v.replace('_', ' ')}"
    elif sev in ("warning", "critical"):
        state = "No bearing fault confirmed, but overall vibration is elevated"
    else:
        state = "Machine healthy - normal operation"
    action = d.findings[0] if d.findings else "Continue normal monitoring."
    return {"state": state, "action": action,
            "badge": _BADGE.get(sev, "UNKNOWN"), "color": _COLOR.get(sev, "watch")}


def build_web_report(path, *, cfg=None, manual_rpm=None, with_advice=True) -> dict:
    cfg = cfg or load_config()
    rpm = manual_rpm if manual_rpm is not None else float(cfg["shaft"]["rpm"])
    d = diagnose(path, manual_rpm=rpm, cfg=cfg)
    return assemble_web_report(d, path, cfg=cfg, with_advice=with_advice)


def assemble_web_report(d, path, *, cfg=None, with_advice=True,
                        advice: dict | None = None) -> dict:
    """Assemble the web report (chart arrays + operator summary + advice) from an
    EXISTING physics Diagnosis. Split out of build_web_report so the watcher /
    process_recording path can persist full reports WITHOUT re-running diagnose().
    Pass `advice` ({text, citations, backend}) when it is already computed - the
    advisor (an LLM call on the groq backend) is then NOT invoked again."""
    cfg = cfg or load_config()

    # chart data from the raw channels
    model_fs = float(cfg["resample"]["model_fs"])
    rec = load_oros(path, verbose=False)
    acc = resample_signal(rec.channel(cfg["routing"]["model"][0]), rec.fs, model_fs, verbose=False)
    f1, a1 = compute_spectrum(acc, model_fs)
    f2, a2 = envelope_spectrum(acc, model_fs, cfg=cfg)
    geom = ff.BearingGeometry.from_config(cfg)
    fr = d.shaft["fr_hz"]
    lines = [l for l in ff.fault_lines(fr, geom, cfg=cfg)
             if l.kind in ("harmonic", "shaft") and l.order <= 3 and l.hz <= 1000]
    fault_lines = [{"label": l.label, "hz": round(l.hz, 2), "family": l.family} for l in lines]

    wc = (cfg.get("api", {}) or {}).get("web_charts", {}) or {}
    spec_fmax = float(wc.get("spectrum_fmax_hz", 1000.0))
    env_fmax = float(wc.get("envelope_fmax_hz", 500.0))
    spec_f, spec_a = _downsample(f1, a1, fmax=spec_fmax)
    env_f, env_a = _downsample(f2, a2, fmax=env_fmax)

    orbit = None
    try:
        names = cfg["routing"]["physics"]
        d1 = rec.channel(names[0]); d2 = rec.channel(names[1])
        seg = int(min(len(d1), 8 * rec.fs / max(fr, 1e-6)))  # ~8 revolutions
        x = d1[:seg] - np.mean(d1[:seg]); y = d2[:seg] - np.mean(d2[:seg])
        if len(x) > 1500:
            idx = np.linspace(0, len(x) - 1, 1500).astype(int)
            x, y = x[idx], y[idx]
        orbit = {"x": (x * 1e6).round(3).tolist(), "y": (y * 1e6).round(3).tolist(),
                 "unit": "um"}
    except Exception:  # noqa: BLE001 - orbit optional
        orbit = None

    report = {
        "file": Path(path).name,
        "source_file": Path(path).name,   # alias: the watcher-path consumers use this key
        "verdict": d.verdict, "severity": d.severity, "health_index": d.health_index,
        # recording metadata (Bug 3.3 fix: the endpoint persists the web report,
        # so it needs the same measured-from-file fields process_recording stores)
        "fs_source": d.fs_source, "duration_s": d.duration_s, "n_samples": d.n_samples,
        "shaft": d.shaft, "geometry": d.geometry,
        "iso": d.iso, "summary": d.summary, "findings": d.findings,
        "operator": _operator_summary(d),
        "matched": sorted(d.matches, key=lambda m: -m["amp"])[:12],
        "fault_families": d.fault_families,
        "charts": {
            "spectrum": {"freqs_hz": spec_f, "amp": spec_a, "fmax": spec_fmax},
            "envelope": {"freqs_hz": env_f, "amp": env_a, "fmax": env_fmax,
                         "fault_lines": fault_lines},
            "orbit": orbit,
        },
    }
    # advanced Signal-Lab charts from LIVE data (W3 parity). Each is resilient:
    # a failure drops that one panel to null, exactly like orbit above.
    _lab = {
        "waveform": lambda: _lab_waveform(acc, model_fs, fr, wc),
        "spectrogram": lambda: _lab_spectrogram(acc, model_fs),
        "sk": lambda: _lab_sk(acc, model_fs, cfg),
        "cepstrum": lambda: _lab_cepstrum(acc, model_fs, cfg),
        "attribution": lambda: _lab_attribution(f2, a2, fr, geom, cfg),
        "emd": lambda: _lab_emd(acc, model_fs, cfg),
    }
    for _key, _fn in _lab.items():
        try:
            report["charts"][_key] = _fn()
        except Exception:  # noqa: BLE001 - any lab chart is optional
            report["charts"][_key] = None
    # signal-processing severity indicators (UI shows them only on a confirmed fault)
    try:
        report["severity_detail"] = _severity_detail(d, acc, report["charts"].get("sk"))
    except Exception:  # noqa: BLE001 - severity detail is optional
        report["severity_detail"] = None
    # three-expert fusion (physics + model + DSP, reliability-gated). Optional and
    # resilient: a failure drops the panel to null, exactly like the lab charts.
    report["fusion"] = None
    if cfg.get("fusion", {}).get("enabled", False):
        try:
            report["fusion"] = _fuse_experts(acc, model_fs, d, cfg)
        except Exception:  # noqa: BLE001 - fusion is additive, never blocks the report
            report["fusion"] = None
    if advice is not None:
        report["advice"] = advice
    elif with_advice:
        adv = advise(diagnosis_from_physics(d), cfg=cfg)
        report["advice"] = {"text": adv["advice"], "citations": adv["citations"],
                            "backend": adv["backend"]}
    return _jsonable(report)


def build_explain(path, *, cfg=None, manual_rpm=None) -> dict:
    """7b: model-vs-physics agreement + XAI for an uploaded recording. Serves
    the checkpoint resolved by model/serving.py (ZHT1-transferred preferred,
    CWRU-pretrained fallback); physics is authoritative either way - that
    honest framing is returned in `note`."""
    cfg = cfg or load_config()
    from model.serving import resolve_serve_checkpoint
    from xai.attribution import load_model
    from xai.counterfactual import counterfactual
    from xai.physics_agreement import check_agreement
    ckpt, stage = resolve_serve_checkpoint(cfg)
    if ckpt is None:
        return {"available": False,
                "note": "No pretrained model available; run model.pretrain_cwru."}
    model, ck, dev = load_model(ckpt, cfg=cfg)
    model_fs = float(cfg["resample"]["model_fs"])
    rpm = manual_rpm if manual_rpm is not None else float(cfg["shaft"]["rpm"])
    rec = load_oros(path, verbose=False)
    acc = resample_signal(rec.channel(cfg["routing"]["model"][0]), rec.fs, model_fs, verbose=False)
    geom = ff.BearingGeometry.from_config(cfg)
    rep = check_agreement(model, acc, model_fs, window_size=ck["window_size"],
                          geom=geom, fr_hz=rpm / 60.0, cfg=cfg, device=dev)
    win = acc[len(acc) // 2: len(acc) // 2 + ck["window_size"]]
    cf = counterfactual(model, win, fs=model_fs, device=dev, cfg=cfg)
    return _jsonable({
        "available": True,
        "predicted": rep["predicted"], "confidence": rep["confidence"],
        "probs": rep["probs"], "physics_family": rep["physics_family"],
        "agree": rep["agree"], "physics_energy": rep["physics_energy"],
        "overlay": rep["overlay"], "model_top_freqs": rep["model_top_freqs"],
        "counterfactual": {"success": cf["success"],
                           "rel_change_pct": cf["rel_l2_change"],
                           "top_changed_freqs": cf["top_changed_freqs"][:5]},
        "arch": ck["arch"],
        "stage": stage,
        "note": ("Model is ZHT1-transferred (Stage 2). The model, physics and DSP are "
                 "co-equal experts fused by a condition-aware gate; disagreements are "
                 "surfaced, not hidden."
                 if stage == "transferred" else
                 "Model is CWRU-pretrained - INDICATIVE on ZHT1 until Stage-2 transfer. "
                 "Fused with physics and DSP as co-equal experts; disagreements surfaced."),
    })


if __name__ == "__main__":
    import json
    import sys
    from tests.verify_phase0 import find_healthy_recording
    p = sys.argv[1] if len(sys.argv) > 1 else str(find_healthy_recording())
    rep = build_web_report(p, with_advice=False)
    print(json.dumps({k: rep[k] for k in ("file", "verdict", "severity",
          "health_index", "operator")}, indent=2))
    print("chart sizes:", {k: (len(v["freqs_hz"]) if v and "freqs_hz" in v else
          ("orbit" if v else None)) for k, v in rep["charts"].items()})
