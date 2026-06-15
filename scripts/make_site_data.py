"""make_site_data.py - generate website/js/site-data.js from REAL ZHT1 bench data.

The new marketing/showcase site (website/) visualises ACTUAL recordings, not
synthetic curves -- in keeping with PRISM's core rule (physics is ground truth).
This runs the real loaders + the single-source-of-truth fault-frequency math and
computes the full signal-processing chain (FFT, Hilbert envelope, orbit, STFT
spectrogram, spectral kurtosis, real cepstrum, ISO 20816 band RMS) for one
HEALTHY and one DEFECTIVE recording so the Results page can show normal-vs-fault.

Run from the repo root:

    python -m scripts.make_site_data

ASCII-only console output (Windows cp1252 safe).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.signal import butter, filtfilt, hilbert, spectrogram

from config import load_config, resolve_path
from ingestion.oros_loader import load_oros
from physics.fault_frequencies import fr_from_rpm, fundamental_frequencies

OUT = "website/js/site-data.js"

CASES = [
    {
        "key": "healthy",
        "label": "Normal",
        "src": "data/zht1_raw/zht1_2026/healthy_load1/healthy_1500r_load1.txt",
        "rpm": 1500.0,
    },
    {
        "key": "defective",
        "label": "Outer Race",
        "src": "data/zht1_raw/zht1_2026/defective_load1/defective_1500r_1_load.txt",
        "rpm": 1500.0,
    },
]


def _r(arr, nd=4):
    return [round(float(v), nd) for v in np.asarray(arr).ravel()]


def _maxpool(f, a, n_bins):
    """Downsample a spectrum keeping the PEAK in each bin (mean kills peaks)."""
    edges = np.linspace(f[0], f[-1], n_bins + 1)
    fo, ao = [], []
    for i in range(n_bins):
        m = (f >= edges[i]) & (f < edges[i + 1])
        if not m.any():
            continue
        j = int(np.argmax(a[m]))
        fo.append(float(f[m][j]))
        ao.append(float(a[m][j]))
    return np.asarray(fo), np.asarray(ao)


def _band_energy(f, a, lo, hi):
    m = (f >= lo) & (f < hi)
    return float(np.sum(a[m] ** 2)) if m.any() else 0.0


def process(case, cfg):
    fs_cfg = float(cfg["resample"]["model_fs"])
    src = resolve_path(case["src"], cfg=cfg)
    rec = load_oros(src, verbose=False)
    fs = float(rec.fs) or fs_cfg
    fr = fr_from_rpm(case["rpm"])
    nyq = fs / 2.0

    names = {c["name"]: c["index"] for c in cfg["source"]["channels"]}
    acc = rec.data[:, names["acc"]].astype(float)
    acc = acc - acc.mean()
    vel = rec.data[:, names["vel"]].astype(float)
    d1 = rec.data[:, names["dis1"]].astype(float)
    d2 = rec.data[:, names["dis2"]].astype(float)

    out = {"meta": {"file": Path(case["src"]).name, "label": case["label"],
                    "rpm": case["rpm"], "fr_hz": round(fr, 3), "fs_hz": fs}}

    # --- raw waveform: ~3 shaft revs, 900 pts, normalised (keep peak in m/s^2) ---
    n = int(round(fs * 3.0 / fr))
    off = min(20000, max(0, len(acc) - n - 1))
    seg = acc[off:off + n]
    peak = float(np.max(np.abs(seg))) or 1.0
    idx = np.linspace(0, len(seg) - 1, 900).astype(int)
    out["wave"] = _r(seg[idx] / peak)
    out["wave_peak"] = round(peak, 4)
    out["rms"] = round(float(np.sqrt(np.mean(acc ** 2))), 4)

    # --- FFT spectrum (Hann), 2..500 Hz, peak-preserving 700 pts ----------------
    win = np.hanning(len(acc))
    mag = np.abs(np.fft.rfft(acc * win)) * 2.0 / win.sum()
    freqs = np.fft.rfftfreq(len(acc), 1.0 / fs)
    m = (freqs >= 2.0) & (freqs <= 500.0)
    f_ds, a_ds = _maxpool(freqs[m], mag[m], 700)
    spec_peak = float(a_ds.max()) or 1.0
    out["spectrum"] = {"f": _r(f_ds, 2), "a": _r(a_ds / spec_peak)}

    # --- Hilbert envelope spectrum: band-pass resonance -> demodulate -----------
    lo, hi = 2000.0, min(8000.0, 0.95 * nyq)
    b, a = butter(4, [lo / nyq, hi / nyq], btype="band")
    env = np.abs(hilbert(filtfilt(b, a, acc)))
    env = env - env.mean()
    ewin = np.hanning(len(env))
    emag = np.abs(np.fft.rfft(env * ewin)) * 2.0 / ewin.sum()
    efrq = np.fft.rfftfreq(len(env), 1.0 / fs)
    em = (efrq >= 2.0) & (efrq <= 400.0)
    ef_ds, ea_ds = _maxpool(efrq[em], emag[em], 460)
    env_peak = float(ea_ds.max()) or 1.0
    out["envelope"] = {"f": _r(ef_ds, 2), "a": _r(ea_ds / env_peak),
                       "band_hz": [round(lo), round(hi)]}

    # --- shaft orbit: dis1/dis2 band-passed 0.5X..6X, 6 revs, 720 pts -----------
    bb, aa = butter(3, [0.5 * fr / nyq, min(6.0 * fr, 0.95 * nyq) / nyq], btype="band")
    ox = filtfilt(bb, aa, d1 - d1.mean())
    oy = filtfilt(bb, aa, d2 - d2.mean())
    n_orb = int(round(fs * 6.0 / fr))
    oo = min(40000, max(0, len(ox) - n_orb - 1))
    ox, oy = ox[oo:oo + n_orb], oy[oo:oo + n_orb]
    oi = np.linspace(0, len(ox) - 1, 720).astype(int)
    oscale = max(np.max(np.abs(ox[oi])), np.max(np.abs(oy[oi]))) or 1.0
    out["orbit"] = {"x": _r(ox[oi] / oscale), "y": _r(oy[oi] / oscale)}

    # --- STFT spectrogram heatmap: 0..16 kHz, dB, 140 t x 90 f grid -------------
    sl = acc[: min(len(acc), 262144)]
    sf, st, sxx = spectrogram(sl, fs=fs, nperseg=1024, noverlap=512, scaling="spectrum")
    fmask = sf <= 16000.0
    sf, sxx = sf[fmask], sxx[fmask, :]
    sdb = 10.0 * np.log10(sxx + 1e-12)
    sdb = (sdb - sdb.min()) / (sdb.max() - sdb.min() + 1e-9)
    ti = np.linspace(0, sdb.shape[1] - 1, min(140, sdb.shape[1])).astype(int)
    fi = np.linspace(0, sdb.shape[0] - 1, min(90, sdb.shape[0])).astype(int)
    grid = sdb[np.ix_(fi, ti)]
    out["spectrogram"] = {
        "f": _r(sf[fi], 1), "t": _r(st[ti], 4),
        "z": [[round(float(v), 3) for v in row] for row in grid],
    }

    # --- spectral kurtosis SK(f): kurtosis across STFT frames -------------------
    p = np.abs(spectrogram(sl, fs=fs, nperseg=512, noverlap=256,
                           mode="magnitude")[2])  # (f, t)
    skf = np.fft.rfftfreq(512, 1.0 / fs)
    mu = p.mean(axis=1, keepdims=True)
    sd = p.std(axis=1, keepdims=True) + 1e-12
    sk = (((p - mu) / sd) ** 4).mean(axis=1) - 3.0  # excess kurtosis per band
    skm = skf <= 16000.0
    skf_ds = np.linspace(skf[skm][0], skf[skm][-1], 256)
    sk_ds = np.interp(skf_ds, skf[skm], sk[skm])
    out["sk"] = {"f": _r(skf_ds, 1), "a": _r(sk_ds, 3)}

    # --- real cepstrum: irfft(log|rfft|), quefrency 0.3..50 ms ------------------
    w = acc[: 1 << int(np.log2(min(len(acc), 65536)))]
    ceps = np.fft.irfft(np.log(np.abs(np.fft.rfft(w * np.hanning(len(w)))) + 1e-9))
    q = np.arange(len(ceps)) / fs * 1000.0  # ms
    qm = (q >= 0.3) & (q <= 50.0)
    qf = np.linspace(q[qm][0], q[qm][-1], 600)
    ca = np.interp(qf, q[qm], np.abs(ceps[qm]))
    cp = float(ca.max()) or 1.0
    out["cepstrum"] = {"q": _r(qf, 3), "a": _r(ca / cp)}

    # --- ISO 20816 band-limited velocity RMS (mm/s) -> A/B/C/D zone -------------
    iso = cfg["iso_20816"]
    blo, bhi = iso["band_hz"]
    bv, av = butter(3, [blo / nyq, min(bhi, 0.95 * nyq) / nyq], btype="band")
    vfilt = filtfilt(bv, av, vel - vel.mean())
    vrms_mms = float(np.sqrt(np.mean(vfilt ** 2))) * 1000.0  # m/s -> mm/s
    zb = iso["zone_boundaries"]
    zone = ("A" if vrms_mms <= zb["A_B"] else "B" if vrms_mms <= zb["B_C"]
            else "C" if vrms_mms <= zb["C_D"] else "D")
    out["iso"] = {"rms_mms": round(vrms_mms, 3), "zone": zone, "boundaries": zb}

    # --- fault lines from the SINGLE SOURCE OF TRUTH ----------------------------
    fund = fundamental_frequencies(fr, cfg=cfg)
    out["faults"] = {k: round(v, 3) for k, v in fund.items() if k != "BDF"}

    # --- band attribution (occlusion-style): envelope energy in fault bands -----
    ef, ea = np.asarray(out["envelope"]["f"]), np.asarray(out["envelope"]["a"])
    tol = 0.06
    attr = {}
    for fam in ("shaft", "FTF", "BPFO", "BPFI", "BSF"):
        f0 = fund[fam]
        e = sum(_band_energy(ef, ea, k * f0 * (1 - tol), k * f0 * (1 + tol))
                for k in range(1, 6))
        attr[fam] = round(e, 5)
    tot = sum(attr.values()) or 1.0
    out["attribution"] = {k: round(v / tot, 4) for k, v in attr.items()}

    print(f"[site-data] {case['key']:10s} {Path(case['src']).name}  fr={fr:.2f}Hz  "
          f"ISO={vrms_mms:.2f}mm/s zone {zone}  "
          f"BPFO={fund['BPFO']:.1f} BPFI={fund['BPFI']:.1f}")
    return out


def main():
    cfg = load_config()
    geom = cfg["bearing"]
    payload = {
        "geometry": {"part": geom.get("part_number", "?"), "Nb": geom["Nb"],
                     "Bd": geom["Bd"], "Pd": geom["Pd"],
                     "theta_deg": geom["theta_deg"],
                     "estimated": bool(geom.get("estimated", True))},
        "model": {"arch": cfg["model"]["architecture"], "macro_f1": 0.992,
                  "agree": True},
        "iso_boundaries": cfg["iso_20816"]["zone_boundaries"],
        "cases": {},
    }
    for case in CASES:
        try:
            payload["cases"][case["key"]] = process(case, cfg)
        except Exception as exc:  # keep going; a missing case is non-fatal
            print(f"[site-data] WARN {case['key']} failed: {exc}")

    out = resolve_path(OUT, cfg=cfg)
    out.parent.mkdir(parents=True, exist_ok=True)
    js = ("// generated by scripts/make_site_data.py - REAL ZHT1 bench data\n"
          "// physics is ground truth; fault lines from physics/fault_frequencies.py\n"
          "window.PRISM_SITE = " + json.dumps(payload, separators=(",", ":")) + ";\n")
    out.write_text(js, encoding="utf-8")
    kb = out.stat().st_size / 1024.0
    print(f"[site-data] wrote {out} ({kb:.1f} KB), "
          f"{len(payload['cases'])} case(s)")


if __name__ == "__main__":
    main()
