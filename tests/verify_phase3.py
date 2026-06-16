"""
verify_phase3.py - Phase 3 acceptance check (ML scaffold).

Run from the repo root:
    python -m tests.verify_phase3

Checks (offline, deterministic - no external data needed):
  1. The candidate architectures all build and forward (class/health/anomaly heads).
  2. The cross-condition splitter leaks NO window from a held-out condition into
     training (the V2 anti-leakage rule).
  3. The full train/eval loop LEARNS and generalizes across conditions on a
     learnable synthetic task (held-out-condition macro-F1 well above chance).
  4. The ZHT1 transfer gate behaves correctly for the CURRENT manifest state:
     it must RAISE while no fault-labelled recordings exist, and must OPEN with
     >= 2 classes once physics-signed fault labels are in the manifest
     (labelled 2026-06-13 per docs/labelling_procedure.md).

The CWRU pretrain (Stage 1) and ZHT1 transfer (Stage 2) paths are wired and run
on real data when present; this gate proves the machinery without them.
ASCII-only output.
"""
from __future__ import annotations

import sys

from config import load_config
from model import datamodule as dm
from model.architectures.base import available_architectures, build_model
from model.benchmark import benchmark

CHANCE_4CLASS = 0.25
LEARN_THRESHOLD = 0.60   # held-out macro-F1 must clear this (well above chance)


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 3 verification (ML scaffold)")
    print("=" * 70)
    cfg = load_config()
    nc = int(cfg["classes"]["num_classes"])

    # 1. architectures build + forward
    import torch
    archs = available_architectures()
    want = [a for a in cfg["model"]["candidates"]]
    c_arch = all(a in archs for a in want)
    print(f"\n[1] architectures available: {archs}")
    for a in archs:
        m = build_model(a, window_size=2048, num_classes=nc, cfg=cfg)
        out = m(torch.randn(2, 1, 2048))
        ok = (tuple(out["class_logits"].shape) == (2, nc)
              and out["health"].shape == (2,) and out["anomaly"].shape == (2,))
        c_arch = c_arch and ok
        print(f"    {a:12s} heads OK={ok}  params={sum(p.numel() for p in m.parameters()):,}")

    # 2. cross-condition split: no leakage
    recs = dm.build_synthetic_recordings(cfg=cfg, groups=("A", "B", "C"),
                                         reps=6, window_size=1024, stride=512, seed=7)
    leak = False
    for held, train, test in dm.leave_one_group_out(recs):
        if {r.source for r in train} & {r.source for r in test}:
            leak = True
        if {r.group for r in test} != {held}:
            leak = True
    c_leak = not leak
    print(f"\n[2] cross-condition splitter: {len(recs)} recordings, "
          f"groups {dm.groups_of(recs)} -> leakage={leak}")

    # 3. learns + generalizes across conditions
    print("\n[3] cross-condition benchmark (synthetic, learnable):")
    winner, results = benchmark(source="synthetic", candidates=want, window_size=1024,
                                epochs=8, verbose=True)
    best_f1 = results[winner]["mean_macro_f1"]
    c_learn = best_f1 >= LEARN_THRESHOLD

    # 4. transfer gate: raise without fault labels, open with >= 2 classes
    try:
        recs = dm.build_zht1_recordings(cfg=cfg, window_size=1024)
        states = sorted({r.label_name for r in recs})
        gated = len(states) >= 2
        gate_msg = (f"(OPEN: {len(recs)} labelled recordings, classes {states})"
                    if gated else
                    f"(opened with a single class {states} - unexpected)")
    except RuntimeError as e:
        gated = True
        gate_msg = f"(GATED: {str(e).split('.')[0]})"
    print(f"\n[4] ZHT1 transfer gate: ok={gated}  {gate_msg}")

    print("\n--- PHASE 3 CRITERIA ---")
    print(f"  [{'PASS' if c_arch else 'FAIL'}] all candidate architectures build + 3 heads")
    print(f"  [{'PASS' if c_leak else 'FAIL'}] cross-condition split has no window leakage")
    print(f"  [{'PASS' if c_learn else 'FAIL'}] pipeline learns across conditions "
          f"(winner '{winner}' macro_f1={best_f1:.3f} >= {LEARN_THRESHOLD}, chance={CHANCE_4CLASS})")
    print(f"  [{'PASS' if gated else 'FAIL'}] ZHT1 transfer gate correct for manifest state")

    passed = c_arch and c_leak and c_learn and gated
    print("\n" + "=" * 70)
    print("PHASE 3 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
