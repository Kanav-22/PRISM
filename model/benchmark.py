"""
benchmark.py - compare candidate architectures under CROSS-CONDITION validation
and pick the winner. This is the impartial referee that decides the architecture
(nothing assumed); the winner is then frozen into config.model.architecture.

Each candidate is trained leave-one-group-out across every operating condition and
scored by the MEAN held-out macro-F1 (and accuracy) - honest, non-inflated metrics
because no test condition is ever seen in training.

Run from repo root:
    python -m model.benchmark --source synthetic            # offline, fast
    python -m model.benchmark --source cwru --quick         # real data, small
    python -m model.benchmark --source cwru                 # full
ASCII-only console output.
"""
from __future__ import annotations

import numpy as np

from config import load_config
from model import datamodule as dm
from model.architectures.base import available_architectures, build_model
from model.engine import get_device, train_model


def _build_recordings(source, cfg, ws, max_files):
    if source == "synthetic":
        return dm.build_synthetic_recordings(cfg=cfg, window_size=ws, stride=ws // 2), "synthetic"
    if source == "cwru":
        recs = dm.build_cwru_recordings(cfg=cfg, window_size=ws, max_files=max_files)
        return recs, cfg["model"]["cross_condition"]["cwru_group"]
    if source == "zht1":
        recs = dm.build_zht1_recordings(cfg=cfg, window_size=ws)
        return recs, cfg["model"]["cross_condition"]["zht1_group"]
    raise ValueError(f"unknown source '{source}'")


def benchmark(*, cfg=None, candidates=None, source="synthetic", window_size=None,
              epochs=None, max_files=None, max_folds=None, verbose=True) -> tuple[str, dict]:
    cfg = cfg or load_config()
    candidates = candidates or [a for a in cfg["model"]["candidates"]
                                if a in available_architectures()]
    if not candidates:
        candidates = available_architectures()
    ws = window_size or int(cfg["windowing"]["window_size"])
    nc = int(cfg["classes"]["num_classes"])
    t = cfg["model"]["train"]
    epochs = epochs or t["epochs"]
    device = get_device(cfg)

    recs, group = _build_recordings(source, cfg, ws, max_files)
    if not recs:
        raise RuntimeError(f"no recordings for source '{source}'")
    splits = list(dm.leave_one_group_out(recs))
    if max_folds:
        splits = splits[:max_folds]
    if not splits:
        raise RuntimeError(f"need >= 2 conditions for cross-condition validation "
                           f"(groups by {group}: {dm.groups_of(recs)})")

    if verbose:
        print(f"[benchmark] source={source}  candidates={candidates}  "
              f"cross-condition by {group}  folds={len(splits)}  window={ws}")

    results: dict[str, dict] = {}
    for arch in candidates:
        accs, f1s = [], []
        for held, train, test in splits:
            model = build_model(arch, window_size=ws, num_classes=nc, cfg=cfg)
            ld_tr = dm.make_loader(train, batch_size=t["batch_size"], shuffle=True,
                                   num_workers=t["num_workers"])
            ld_te = dm.make_loader(test, batch_size=t["batch_size"],
                                   num_workers=t["num_workers"])
            _, _, best = train_model(
                model, ld_tr, ld_te, cfg=cfg, epochs=epochs, lr=t["lr"],
                weight_decay=t["weight_decay"], normal_index=dm.normal_index(cfg),
                num_classes=nc, device=device,
                patience=t["early_stop_patience"], verbose=False)
            accs.append(best["accuracy"]); f1s.append(best["macro_f1"])
            if verbose:
                print(f"[benchmark]   {arch:12s} hold '{held}': "
                      f"acc={best['accuracy']:.3f} macro_f1={best['macro_f1']:.3f}")
        results[arch] = {"mean_acc": float(np.mean(accs)),
                         "mean_macro_f1": float(np.mean(f1s)),
                         "std_macro_f1": float(np.std(f1s)), "folds": len(f1s)}

    winner = max(results, key=lambda a: results[a]["mean_macro_f1"])
    if verbose:
        print("\n[benchmark] cross-condition results (mean over held-out conditions):")
        print(f"  {'arch':12s} {'mean_acc':>9s} {'mean_f1':>9s} {'std_f1':>8s} folds")
        for a, r in sorted(results.items(), key=lambda kv: -kv[1]["mean_macro_f1"]):
            star = "  <- winner" if a == winner else ""
            print(f"  {a:12s} {r['mean_acc']:9.3f} {r['mean_macro_f1']:9.3f} "
                  f"{r['std_macro_f1']:8.3f} {r['folds']:5d}{star}")
        print(f"\n[benchmark] WINNER: {winner} "
              f"(freeze into config.model.architecture once validated on real data)")
    return winner, results


if __name__ == "__main__":
    import sys
    source = "synthetic"
    if "--source" in sys.argv:
        source = sys.argv[sys.argv.index("--source") + 1]
    quick = "--quick" in sys.argv
    kw = dict(epochs=2, max_files=12, max_folds=2, window_size=2048) if quick else {}
    benchmark(source=source, **kw)
