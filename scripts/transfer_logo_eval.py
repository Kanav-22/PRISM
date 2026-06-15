"""
transfer_logo_eval.py - honest leave-one-speed-out evaluation of Stage-2 transfer.

For EVERY speed group: fine-tune the CWRU-pretrained checkpoint on all other
speeds, evaluate on the held-out speed (no window leakage; recording-level
split per model/datamodule). Prints a per-holdout table + mean. This is the
evidence backing the architecture freeze.

Run from repo root:  python -m scripts.transfer_logo_eval
ASCII-only output.
"""
from __future__ import annotations

from model import datamodule as dm
from model.transfer_zht1 import transfer


def main() -> int:
    recs = dm.build_zht1_recordings(verbose=True)   # loaded ONCE for all holdouts
    groups = sorted(dm.groups_of(recs), key=float)
    print(f"[logo] {len(recs)} recordings, {len(groups)} speed groups: "
          + ", ".join(g.rstrip('.0') or g for g in groups), flush=True)
    print()

    results = []
    for g in groups:
        train, test = dm.holdout_split(recs, g)
        if not train or not test:
            print(f"[logo] skip {g}: empty split")
            continue
        m = transfer(holdout=g, save=False, verbose=False, recordings=recs)
        results.append((g, m))
        print(f"[logo] holdout {float(g):>6.0f} rpm: acc={m['accuracy']:.3f} "
              f"macro_f1={m['macro_f1']:.3f} n={m['n']}")

    accs = [m["accuracy"] for _, m in results]
    f1s = [m["macro_f1"] for _, m in results]
    print()
    print("[logo] ============ SUMMARY ============")
    print(f"[logo] holdouts: {len(results)}")
    print(f"[logo] mean acc      = {sum(accs)/len(accs):.3f} "
          f"(min {min(accs):.3f}, max {max(accs):.3f})")
    print(f"[logo] mean macro_f1 = {sum(f1s)/len(f1s):.3f} "
          f"(min {min(f1s):.3f}, max {max(f1s):.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
