"""make_figs.py - generate the paper's system figures from the REAL codebase.

Every figure here is produced by the production code paths (twin.signals,
physics.spectrum, physics.emd, physics.spectral_kurtosis, the analytic-gate
equation), not drawn by hand - so the paper's figures are genuine system
outputs. Writes PNGs into docs/paper/figs/.

Run from the repo root:  python docs/paper/make_figs.py
ASCII-only console output.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import load_config
from physics import fault_frequencies as ff
from physics.emd import eemd, imf_features
from physics.spectral_kurtosis import spectral_kurtosis
from physics.spectrum import envelope_spectrum
from twin.signals import synth_channels

OUT = Path(__file__).parent / "figs"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
    "figure.dpi": 300, "savefig.dpi": 300, "savefig.bbox": "tight",
    "axes.linewidth": 0.6, "lines.linewidth": 0.8,
})

cfg = load_config()
FS = float(cfg["source"]["source_fs"])
RPM = float(cfg["shaft"]["rpm"])
FR = RPM / 60.0
GEOM = ff.BearingGeometry.from_config(cfg)
FUNDS = ff.fundamental_frequencies(FR, GEOM)
RNG = lambda s: np.random.default_rng(s)  # noqa: E731


def _twin(cond, seed=7):
    ch = synth_channels(cond, RPM, FS, severity="warning", load="none",
                        duration_s=3.0, rng=RNG(seed), cfg=cfg)
    return ch["acc"]


# ---------------------------------------------------------------------------
# Fig: twin outer-race signal -- raw waveform + envelope spectrum w/ BPFO comb
# ---------------------------------------------------------------------------
def fig_twin_signal():
    acc = _twin("outer_race")
    bpfo = FUNDS["BPFO"]
    fig, ax = plt.subplots(2, 1, figsize=(3.45, 2.9),
                           gridspec_kw={"height_ratios": [1, 1.2], "hspace": 0.85})
    # (a) 60 ms of raw waveform: ~6 impact periods at BPFO
    n = int(0.060 * FS)
    t = np.arange(n) / FS * 1000.0
    ax[0].plot(t, acc[:n], color="#333333", lw=0.5)
    per_ms = 1000.0 / bpfo
    for k in range(1, 7):
        ax[0].axvline(k * per_ms, color="#b03030", lw=0.6, ls=":", alpha=0.8)
    ax[0].set_xlabel("time (ms)")
    ax[0].set_ylabel("acc (m/s$^2$)")
    ax[0].set_title("(a) raw waveform; dotted lines every $1/f_{BPFO}$", loc="left")
    # (b) envelope spectrum with the BPFO harmonic comb marked
    f, a = envelope_spectrum(acc, FS, cfg=cfg)
    m = f <= 500.0
    ax[1].plot(f[m], a[m], color="#1a1a1a", lw=0.7)
    for h in range(1, 6):
        ax[1].axvline(h * bpfo, color="#b03030", lw=0.7, ls="--", alpha=0.85)
        ax[1].text(h * bpfo, ax[1].get_ylim()[1] * 0.02, f"{h}x",
                   ha="center", va="bottom", fontsize=6, color="#b03030")
    ax[1].axvline(FR, color="#3060b0", lw=0.7, ls="-.", alpha=0.8)
    ax[1].text(FR, ax[1].get_ylim()[1] * 0.02, "1x shaft", ha="center",
               va="bottom", fontsize=6, color="#3060b0")
    ax[1].set_xlabel("frequency (Hz)")
    ax[1].set_ylabel("envelope amp.")
    ax[1].set_title("(b) Hilbert-envelope spectrum; dashed lines = BPFO harmonics",
                    loc="left")
    fig.savefig(OUT / "fig_twin_signal.png")
    plt.close(fig)
    print(f"[figs] fig_twin_signal.png  (BPFO = {bpfo:.1f} Hz at {RPM:.0f} rpm)")


# ---------------------------------------------------------------------------
# Fig: healthy vs faulted envelope spectra (same speed, same noise seed)
# ---------------------------------------------------------------------------
def fig_envelope_compare():
    fig, ax = plt.subplots(1, 1, figsize=(3.45, 1.9))
    for cond, color, label in (("normal", "#3060b0", "healthy"),
                               ("outer_race", "#b03030", "outer-race fault")):
        f, a = envelope_spectrum(_twin(cond), FS, cfg=cfg)
        m = f <= 500.0
        ax.plot(f[m], a[m], color=color, lw=0.7, label=label,
                alpha=0.9 if cond != "normal" else 0.8)
    for h in range(1, 6):
        ax.axvline(h * FUNDS["BPFO"], color="#b03030", lw=0.5, ls="--", alpha=0.4)
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("envelope amp.")
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(OUT / "fig_envelope_compare.png")
    plt.close(fig)
    print("[figs] fig_envelope_compare.png")


# ---------------------------------------------------------------------------
# Fig: spectral kurtosis SK(f), healthy vs faulted (the DSP expert's gate)
# ---------------------------------------------------------------------------
def fig_sk():
    fig, ax = plt.subplots(1, 1, figsize=(3.45, 1.9))
    for cond, color, label in (("normal", "#3060b0", "healthy"),
                               ("outer_race", "#b03030", "outer-race fault")):
        f, sk = spectral_kurtosis(_twin(cond), FS, cfg=cfg)
        ax.plot(f / 1000.0, sk, color=color, lw=0.7, label=label)
    thr = float(cfg["physics"]["spectral_kurtosis"]["threshold"])
    ax.axhline(thr, color="#555555", lw=0.6, ls=":")
    ax.text(0.2, thr, " impulsive threshold", va="bottom", fontsize=6, color="#555555")
    ax.set_xlabel("frequency (kHz)")
    ax.set_ylabel("spectral kurtosis")
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(OUT / "fig_sk.png")
    plt.close(fig)
    print("[figs] fig_sk.png")


# ---------------------------------------------------------------------------
# Fig: EEMD IMF stack on an impact signal (the Workbench panel, on paper)
# ---------------------------------------------------------------------------
def fig_eemd():
    acc = _twin("outer_race")
    seg = int(cfg["physics"]["emd"].get("segment", 4096))
    start = (acc.size - seg) // 2
    x = acc[start:start + seg]
    imfs, _res = eemd(x, FS, cfg=cfg)
    feats = imf_features(imfs, FS)
    show = min(5, imfs.shape[0])
    sel = int(np.argmax([f["kurtosis"] for f in feats[:show]]))
    t = np.arange(seg) / FS * 1000.0
    fig, axes = plt.subplots(show, 1, figsize=(3.45, 3.0), sharex=True,
                             gridspec_kw={"hspace": 0.15})
    for i in range(show):
        a = axes[i]
        col = "#b03030" if i == sel else "#666666"
        a.plot(t, imfs[i], color=col, lw=0.45)
        a.set_yticks([])
        ftxt = feats[i]
        a.set_ylabel(f"IMF{i + 1}", rotation=0, ha="right", va="center", fontsize=7)
        a.text(1.0, 1.02, f"~{ftxt['freq_hz']:.0f} Hz  k={ftxt['kurtosis']:.1f}",
               transform=a.transAxes, ha="right", va="bottom", fontsize=6,
               color=col)
        for s in ("top", "right", "left"):
            a.spines[s].set_visible(False)
    axes[-1].set_xlabel("time (ms)")
    axes[0].set_title(f"EEMD ({cfg['physics']['emd']['ensembles']} ensembles); "
                      f"IMF{sel + 1} = fault-carrier candidate", loc="left")
    fig.savefig(OUT / "fig_eemd.png")
    plt.close(fig)
    print(f"[figs] fig_eemd.png  (selected IMF{sel + 1})")


# ---------------------------------------------------------------------------
# Fig: the analytic gate's response (Eq. gate) -- weight vs own reliability
# ---------------------------------------------------------------------------
def fig_gate():
    acfg = cfg["fusion"]["analytic"]
    base = acfg["base_weights"]
    gain = float(acfg["reliability_gain"])
    r = np.linspace(0.0, 1.0, 201)
    fig, ax = plt.subplots(1, 1, figsize=(3.45, 2.0))
    colors = {"physics": "#3060b0", "model": "#b03030", "dsp": "#3a8a4a"}
    # sweep each expert's own reliability with the other two held at 0.5
    for name in ("physics", "model", "dsp"):
        w_swept = base[name] * (1.0 + gain * (2.0 * r - 1.0))
        w_others = sum(base[o] for o in base if o != name)  # others at r=0.5 -> x1.0
        w = w_swept / (w_swept + w_others)
        ax.plot(r, w, color=colors[name], lw=1.0,
                label=f"{name} (base {base[name]:.2f})")
        ax.axhline(base[name], color=colors[name], lw=0.5, ls=":", alpha=0.5)
    ax.set_xlabel("expert's own reliability $r_i$ (others at 0.5)")
    ax.set_ylabel("fused weight $w_i$")
    ax.set_ylim(0.0, 0.65)
    ax.legend(frameon=False, loc="upper left")
    fig.savefig(OUT / "fig_gate.png")
    plt.close(fig)
    print("[figs] fig_gate.png")


if __name__ == "__main__":
    print("=" * 60)
    print("paper figures -- generated from the production code paths")
    print("=" * 60)
    fig_twin_signal()
    fig_envelope_compare()
    fig_sk()
    fig_eemd()
    fig_gate()
    print("Done ->", OUT)
