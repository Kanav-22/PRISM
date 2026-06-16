"""
pretrain_cwru.py - STAGE 1: pretrain on CWRU with leave-one-load-out validation.

CWRU has 4 motor-load levels (0-3 HP) encoded in the filename. We hold one load
out entirely (cross-condition), train on the rest, and report honest held-out
metrics. The best weights are saved for Stage 2 transfer to ZHT1.

Needs CWRU .mat files in config paths.cwru_dir (use the 48 kHz drive-end set so
the resample to model_fs is the clean x16/15; see data/cwru/README.md). The loader
takes fs from config.cwru.fs - keep it matched to the files you place there.

Run from repo root:
    python -m model.pretrain_cwru                 # full
    python -m model.pretrain_cwru --quick         # small smoke (few files/epochs)
ASCII-only console output.
"""
from __future__ import annotations

import torch

from config import load_config, resolve_path
from model import datamodule as dm
from model.architectures.base import build_model
from model.engine import get_device, train_model


def pretrain(*, cfg=None, directory=None, arch=None, window_size=None, stride=None,
             epochs=None, holdout=None, max_files=None, save=True, verbose=True) -> dict:
    cfg = cfg or load_config()
    arch = arch or cfg["model"]["candidates"][0]
    ws = window_size or int(cfg["windowing"]["window_size"])
    nc = int(cfg["classes"]["num_classes"])

    recs = dm.build_cwru_recordings(directory, cfg=cfg, window_size=ws, stride=stride,
                                    max_files=max_files, verbose=verbose)
    if not recs:
        raise RuntimeError(
            f"no CWRU recordings in {resolve_path('paths.cwru_dir', cfg=cfg)} "
            "(add 48 kHz drive-end .mat files; see data/cwru/README.md)")

    group = cfg["model"]["cross_condition"]["cwru_group"]
    groups = dm.groups_of(recs)
    held = str(holdout) if holdout is not None else groups[-1]
    train, test = dm.holdout_split(recs, held)
    if not train or not test:
        raise RuntimeError(f"empty cross-condition split for holdout '{held}' "
                           f"(groups by {group}: {groups})")
    if verbose:
        print(f"[pretrain] arch={arch}  cross-condition by {group}={groups}  "
              f"-> HOLD OUT '{held}'  (train {len(train)} recs / test {len(test)} recs)")

    t = cfg["model"]["train"]
    ld_tr = dm.make_loader(train, batch_size=t["batch_size"], shuffle=True,
                           num_workers=t["num_workers"])
    ld_te = dm.make_loader(test, batch_size=t["batch_size"], num_workers=t["num_workers"])

    model = build_model(arch, window_size=ws, num_classes=nc, cfg=cfg)
    best_state, _, best = train_model(
        model, ld_tr, ld_te, cfg=cfg, epochs=epochs or t["epochs"], lr=t["lr"],
        weight_decay=t["weight_decay"], normal_index=dm.normal_index(cfg),
        num_classes=nc, device=get_device(cfg), patience=t["early_stop_patience"],
        verbose=verbose)

    if verbose:
        print(f"[pretrain] held-out load '{held}': acc={best['accuracy']:.3f} "
              f"macro_f1={best['macro_f1']:.3f}")
    if save and best_state is not None:
        out = resolve_path(cfg["model"]["transfer"]["pretrained"], cfg=cfg)
        out.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"arch": arch, "window_size": ws, "num_classes": nc,
                    "state_dict": best_state, "held_out": held, "metrics": best}, out)
        if verbose:
            print(f"[pretrain] saved pretrained weights -> {out}")
    return best


if __name__ == "__main__":
    import sys
    quick = "--quick" in sys.argv
    kw = dict(max_files=8, epochs=2) if quick else {}
    pretrain(**kw)
