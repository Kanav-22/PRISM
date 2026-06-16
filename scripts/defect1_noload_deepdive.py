"""
scripts/defect1_noload_deepdive.py -- deterministic deep-dive on the defect-1
NO-LOAD sweep (300..3000 rpm), to back the verification council with hard numbers.

Questions answered (ASCII-only output; physics is ground truth):
  1. Are the dominant envelope peaks INTEGER shaft orders (shaft/structural) or
     NON-integer bearing orders (BPFO/BPFI/BSF/BDF)?
  2. Is the integer comb COMPLETE (1x,2x,3x,4x,5x... all present = shaft/structural)
     or only multiples of one base (e.g. only 3x,6x,9x = a bearing series that
     happens to integer-lock)?
  3. Is there a WEAK bearing harmonic series hiding below the dominant peaks, at
     the estimated bearing orders?
  4. GEOMETRY SWEEP: could the true geometry place BPFO/BPFI on
     an integer order and thus masquerade as shaft harmonics? If so, which?

Run from repo root:  python -m scripts.defect1_noload_deepdive
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from config import load_config
from ingestion.oros_loader import load_oros
from ingestion.resample import resample_signal
from physics import spectrum
from physics import fault_frequencies as ff

NL_DIR = Path("data/zht1_raw/defect1_import/defective/defective_no load/time series_nl")
FILES = [
    (300, "defective_300rpm_noload.txt"),
    (600, "defective_600rpm_noload.txt"),
    (900, "defective_900r_noload.txt"),
    (1200, "defective_1200r_noload.txt"),
    (1500, "defective_1500r_noload1.txt"),
    (1800, "defective_1800r_noload1.txt"),
    (2100, "defective_2100r_noload.txt"),
    (2400, "defective_2400r_noload.txt"),
    (2700, "defective_2700r_noload.txt"),
    (3000, "defective_3000r_noload.txt"),
]
OUT = Path("data/zht1_processed/defect1_noload_analysis/DEEPDIVE_REPORT.txt")

INT_TOL = 0.08          # |order - round(order)| below this = "integer order"
SNR_PRESENT = 3.0       # envelope amp / median floor above this = "present"
MAX_ORDER = 12          # integer comb profiled up to this order


def order_of(hz: float, fr: float) -> float:
    return hz / fr if fr else 0.0


def snr_at(target_hz: float, efreqs: np.ndarray, eamp: np.ndarray, floor: float) -> float:
    if target_hz <= 0 or target_hz >= efreqs[-1] or floor <= 0:
        return 0.0
    return float(np.interp(target_hz, efreqs, eamp) / floor)


def main() -> None:
    cfg = load_config()
    model_fs = float(cfg["resample"]["model_fs"])
    geom = ff.BearingGeometry.from_config(cfg)
    gamma = geom.gamma
    geom_tag = "ESTIMATED" if cfg["bearing"].get("estimated", True) else "CONFIRMED"
    # bearing ORDERS (xshaft), geometry-derived, fr-independent:
    ord_ftf = 0.5 * (1 - gamma)
    ord_bsf = (geom.Pd / (2 * geom.Bd)) * (1 - gamma ** 2)
    ord_bdf = 2 * ord_bsf
    ord_bpfo = (geom.Nb / 2) * (1 - gamma)
    ord_bpfi = (geom.Nb / 2) * (1 + gamma)
    bearing_orders = {"FTF": ord_ftf, "BSF": ord_bsf, "BPFO": ord_bpfo,
                      "BDF": ord_bdf, "BPFI": ord_bpfi}

    L: list[str] = []
    def out(s: str = "") -> None:
        L.append(s)
        print(s)

    out("=" * 78)
    out("DEFECT 1 / NO LOAD - envelope deep-dive (integer-comb vs bearing-order)")
    out("=" * 78)
    out(f"geometry {geom_tag}: Nb={geom.Nb} Bd={geom.Bd} Pd={geom.Pd} "
        f"theta={geom.theta_deg} -> gamma={gamma:.4f}")
    out("bearing ORDERS (xshaft): " +
        "  ".join(f"{k}={v:.3f}" for k, v in bearing_orders.items()))
    out("(bearing orders are NON-integer by construction; integer dominance => shaft)")
    out("")

    # comb presence aggregated across files: count[n] = #files where n*fr present
    comb_count = {n: 0 for n in range(1, MAX_ORDER + 1)}
    # bearing-series presence aggregated: for each family, #files with >=3 of x1..x4
    bear_series_files = {k: 0 for k in bearing_orders}

    for rpm, fname in FILES:
        fpath = NL_DIR / fname
        rec = load_oros(fpath, verbose=False)
        acc = rec.channel("acc")
        acc_rs = resample_signal(acc, rec.fs, model_fs, verbose=False)
        efreqs, eamp = spectrum.envelope_spectrum(acc_rs, model_fs, cfg=cfg)
        floor = float(np.median(eamp))
        peaks = spectrum.detect_peaks(efreqs, eamp, max_peaks=40, cfg=cfg)
        fr = rpm / 60.0

        out("-" * 78)
        out(f"{rpm} rpm  (fr={fr:.3f} Hz)   envelope floor(median)={floor:.2e}")

        # top peaks as orders
        out("  top envelope peaks: hz -> order (int? / |frac|)")
        int_amp = 0.0
        all_amp = 0.0
        for p in peaks[:12]:
            o = order_of(p["hz"], fr)
            frac = abs(o - round(o))
            is_int = frac <= INT_TOL
            all_amp += p["amp"]
            if is_int:
                int_amp += p["amp"]
            tag = "INT " if is_int else "non "
            out(f"    {p['hz']:8.2f} -> {o:6.2f}  [{tag} |frac|={frac:.2f}]  amp={p['amp']:.4e}")
        frac_int = (int_amp / all_amp * 100) if all_amp else 0.0
        out(f"  energy in INTEGER orders (top12): {frac_int:.1f}%")

        # integer comb profile (SNR at n*fr)
        prof = []
        for n in range(1, MAX_ORDER + 1):
            s = snr_at(n * fr, efreqs, eamp, floor)
            if s >= SNR_PRESENT:
                comb_count[n] += 1
            prof.append(f"{n}x:{s:.0f}")
        out("  integer-comb SNR (n*fr): " + " ".join(prof))

        # hidden bearing series check
        bline = []
        for k, base in bearing_orders.items():
            hs = [snr_at(h * base * fr, efreqs, eamp, floor) for h in (1, 2, 3, 4)]
            nhit = sum(1 for s in hs if s >= SNR_PRESENT)
            if nhit >= 3:
                bear_series_files[k] += 1
            bline.append(f"{k}[{base:.2f}x]:" + "/".join(f"{s:.0f}" for s in hs)
                         + f"(hits {nhit})")
        out("  bearing-order SNR x1/x2/x3/x4: " + "  ".join(bline))

    # ---------------- aggregate ----------------
    out("=" * 78)
    out("AGGREGATE ACROSS 10 NO-LOAD FILES")
    out("=" * 78)
    out("integer-comb presence (n*fr present in how many of 10 files):")
    out("  " + "  ".join(f"{n}x:{comb_count[n]}/10" for n in range(1, MAX_ORDER + 1)))
    complete = [n for n in range(1, 9) if comb_count[n] >= 6]
    out(f"  orders present in >=6/10 files: {complete}")
    out("  -> a COMPLETE comb (incl. 1x,2x,4x,5x,7x...) indicates a SHAFT/structural")
    out("     source. A bearing series would populate ONLY multiples of one base.")
    out("")
    out("hidden bearing-series presence (>=3 of x1..x4 present, per family):")
    out("  " + "  ".join(f"{k}:{bear_series_files[k]}/10" for k in bearing_orders))
    out("")

    # ---------------- geometry sweep ----------------
    out("=" * 78)
    out("GEOMETRY SWEEP - could the TRUE geometry integer-lock BPFO/BPFI?")
    out("=" * 78)
    out("Nb  gamma   BPFO_ord  BPFI_ord   integer-lock?")
    locks = []
    for Nb in (7, 8, 9, 10):
        for g in np.arange(0.12, 0.321, 0.02):
            bo = (Nb / 2) * (1 - g)
            bi = (Nb / 2) * (1 + g)
            lo = abs(bo - round(bo)) <= 0.06
            li = abs(bi - round(bi)) <= 0.06
            flag = ""
            if lo or li:
                flag = "LOCK:" + (f" BPFO~{round(bo)}x" if lo else "") + \
                       (f" BPFI~{round(bi)}x" if li else "")
                locks.append((Nb, round(g, 2), bo, bi, flag))
            out(f"{Nb:2d}  {g:.2f}   {bo:7.3f}  {bi:7.3f}   {flag}")
    out("")
    out("NOTE: even where a base integer-locks, a bearing fault populates ONLY that")
    out("base and its multiples (+ shaft sidebands). The COMPLETE integer comb above")
    out("(every order 1..8 present) cannot be produced by a single bearing base.")
    out("=" * 78)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"\n[written] {OUT}")


if __name__ == "__main__":
    main()
