"""
scripts/defect1_load_compare.py -- THE LOAD-DEPENDENCE TEST for defect 1.

A rolling-element bearing fault generates impacts only when elements are LOADED.
At no load the defect may be silent. So the decisive test is: as load increases
(noload -> load1 -> load2), does a NON-INTEGER bearing-order series (BPFO/BPFI/
BSF/BDF) EMERGE and STRENGTHEN, distinct from the shaft integer-harmonic comb?

This script, for each (load, rpm):
  - computes the envelope spectrum (acc),
  - classifies each detected peak as INTEGER shaft order or NON-integer,
  - flags NON-integer peaks that land on a bearing order (BPFO/BPFI/BSF/BDF x1..x5)
    -- these are NOT integer-comb aliases and are the genuine bearing signature,
  - tracks integer-comb energy vs bearing-order (non-integer) energy.
Then it aggregates per load and prints the load trend + a verdict line.

Run from repo root:  python -m scripts.defect1_load_compare
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from config import load_config
from ingestion.oros_loader import load_oros
from ingestion.resample import resample_signal
from physics import spectrum
from physics import fault_frequencies as ff

BASE = Path("data/zht1_raw/defect1_import/defective")
CONDITIONS = [
    ("noload", BASE / "defective_no load/time series_nl", {
        300: "defective_300rpm_noload.txt", 600: "defective_600rpm_noload.txt",
        900: "defective_900r_noload.txt", 1200: "defective_1200r_noload.txt",
        1500: "defective_1500r_noload1.txt", 1800: "defective_1800r_noload1.txt",
        2100: "defective_2100r_noload.txt", 2400: "defective_2400r_noload.txt",
        2700: "defective_2700r_noload.txt", 3000: "defective_3000r_noload.txt"}),
    ("load1", BASE / "defective_load_light/time_L", {
        300: "defective_300rpm_load1.txt", 600: "defective_600r_load1.txt",
        900: "defective_900r_load1.txt", 1200: "defective_1200r_load1.txt",
        1500: "defective_1500r_load1.txt", 1800: "defective_1800r_load1.txt",
        2100: "defective_2100r_load1.txt", 2400: "defective_2400r_load1.txt",
        2700: "defective_2700r_load1.txt", 3000: "defective_3000r_load1.txt"}),
    ("load2", BASE / "defective_2loads/time", {
        300: "defective_300rpm_load2.txt", 600: "defective_600rpm_load2.txt",
        900: "defective_900rpm_load2.txt", 1200: "defective_1200rpm_load2.txt",
        1500: "defective_1500rpm_load2.txt", 1800: "defective_1800rpm_load2.txt",
        2100: "defective_2100rpm_load2.txt", 2400: "defective_2400rpm_load2.txt",
        2700: "defective_2700rpm_load2.txt", 3000: "defective_3000rpm_load2.txt"}),
]
RPMS = [300, 600, 900, 1200, 1500, 1800, 2100, 2400, 2700, 3000]
OUT = Path("data/zht1_processed/defect1_noload_analysis/LOAD_COMPARE_REPORT.txt")

INT_TOL = 0.10        # |order-round(order)| <= this -> integer shaft order
BEAR_TOL = 0.08       # |order - bearing_order| <= this -> bearing-order match
SNR_MIN = 4.0         # peak amp / median floor to count a bearing peak as real


def main() -> None:
    cfg = load_config()
    model_fs = float(cfg["resample"]["model_fs"])
    geom = ff.BearingGeometry.from_config(cfg)
    g = geom.gamma
    geom_tag = "ESTIMATED" if cfg["bearing"].get("estimated", True) else "CONFIRMED"
    base_orders = {
        "FTF": 0.5 * (1 - g),
        "BSF": (geom.Pd / (2 * geom.Bd)) * (1 - g ** 2),
        "BPFO": (geom.Nb / 2) * (1 - g),
        "BDF": 2 * (geom.Pd / (2 * geom.Bd)) * (1 - g ** 2),
        "BPFI": (geom.Nb / 2) * (1 + g),
    }
    # bearing harmonic orders that are NOT near an integer (so not comb aliases)
    bear_probe = []  # (name, order)
    for name, b in base_orders.items():
        for h in (1, 2, 3, 4, 5):
            o = b * h
            if abs(o - round(o)) > INT_TOL:      # genuinely non-integer
                bear_probe.append((f"{name}x{h}", o))

    L: list[str] = []
    def out(s: str = "") -> None:
        L.append(s); print(s)

    out("=" * 78)
    out("DEFECT 1 - LOAD-DEPENDENCE TEST (does a bearing series emerge with load?)")
    out("=" * 78)
    out(f"geometry {geom_tag} gamma={g:.4f}; bearing orders: " +
        " ".join(f"{k}={v:.3f}" for k, v in base_orders.items()))
    out(f"non-integer bearing probes (order): " +
        " ".join(f"{n}={o:.2f}" for n, o in bear_probe))
    out("")

    agg = {}  # cond -> dict of aggregate metrics
    for cond, cdir, fmap in CONDITIONS:
        out("#" * 78)
        out(f"CONDITION: {cond}")
        out("#" * 78)
        int_fracs, bear_hit_counts, bear_max_snrs = [], [], []
        for rpm in RPMS:
            fpath = cdir / fmap[rpm]
            if not fpath.exists():
                out(f"  {rpm} rpm: MISSING {fpath.name}")
                continue
            rec = load_oros(fpath, verbose=False)
            acc = rec.channel("acc")
            acc_rs = resample_signal(acc, rec.fs, model_fs, verbose=False)
            efreqs, eamp = spectrum.envelope_spectrum(acc_rs, model_fs, cfg=cfg)
            floor = float(np.median(eamp))
            peaks = spectrum.detect_peaks(efreqs, eamp, max_peaks=40, cfg=cfg)
            fr = rpm / 60.0

            int_amp = nonint_amp = 0.0
            bear_hits = []          # (probe_name, order, snr)
            for p in peaks:
                o = p["hz"] / fr
                frac = abs(o - round(o))
                if frac <= INT_TOL:
                    int_amp += p["amp"]
                else:
                    nonint_amp += p["amp"]
                    # is this non-integer peak on a bearing order?
                    for name, bo in bear_probe:
                        if abs(o - bo) <= BEAR_TOL:
                            snr = p["amp"] / floor
                            if snr >= SNR_MIN:
                                bear_hits.append((name, round(o, 2), round(snr)))
                            break
            tot = int_amp + nonint_amp
            int_frac = (int_amp / tot * 100) if tot else 0.0
            bmax = max((h[2] for h in bear_hits), default=0)
            int_fracs.append(int_frac)
            bear_hit_counts.append(len(bear_hits))
            bear_max_snrs.append(bmax)
            hits_str = ", ".join(f"{n}@{o}x(snr{s})" for n, o, s in bear_hits[:6]) or "none"
            out(f"  {rpm:4d} rpm: int-comb={int_frac:5.1f}%  "
                f"bearing-order non-int peaks={len(bear_hits)}  maxSNR={bmax:4d}  [{hits_str}]")
        agg[cond] = {
            "mean_int_frac": float(np.mean(int_fracs)) if int_fracs else 0.0,
            "mean_bear_hits": float(np.mean(bear_hit_counts)) if bear_hit_counts else 0.0,
            "mean_bear_maxsnr": float(np.mean(bear_max_snrs)) if bear_max_snrs else 0.0,
        }
        out("")

    out("=" * 78)
    out("LOAD TREND (mean across 10 rpm)")
    out("=" * 78)
    out(f"{'metric':32s} {'noload':>10s} {'load1':>10s} {'load2':>10s}")
    for key, lab in [("mean_int_frac", "integer-comb energy %"),
                     ("mean_bear_hits", "bearing-order peaks / file"),
                     ("mean_bear_maxsnr", "max bearing-order SNR")]:
        vals = [agg.get(c, {}).get(key, 0.0) for c in ("noload", "load1", "load2")]
        out(f"{lab:32s} {vals[0]:10.1f} {vals[1]:10.1f} {vals[2]:10.1f}")
    out("")
    nl = agg.get("noload", {}); l2 = agg.get("load2", {})
    grew = (l2.get("mean_bear_maxsnr", 0) > 1.5 * nl.get("mean_bear_maxsnr", 0)
            and l2.get("mean_bear_hits", 0) > nl.get("mean_bear_hits", 0))
    out("VERDICT (mechanical, to be reviewed):")
    if grew:
        out("  Bearing-order (non-integer) content GROWS with load -> consistent with a")
        out("  load-activated bearing fault MASKED at no load. Inspect emergent series.")
    else:
        out("  Bearing-order (non-integer) content does NOT systematically grow with load.")
        out("  The integer shaft-harmonic comb dominates at ALL loads -> shaft/structural,")
        out("  not a rolling-element bearing fault (within estimated geometry).")
    out("=" * 78)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"\n[written] {OUT}")


if __name__ == "__main__":
    main()
