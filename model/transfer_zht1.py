"""
transfer_zht1.py - STAGE 2: transfer the CWRU-pretrained model to ZHT1.

Loads the Stage-1 weights, then fine-tunes (smaller lr) on the physics-labelled
ZHT1 dataset with a cross-condition split (leave-one-speed-out by default). This is
GATED: it raises a clear error until the ZHT1 manifest contains fault-class
recordings - there is nothing to transfer to yet.

Run from repo root:  python -m model.transfer_zht1
ASCII-only console output.
"""
from __future__ import annotations

import torch

from config import load_config, resolve_path
from model import datamodule as dm
from model.architectures.base import build_model
from model.engine import get_device, train_model


def _freeze_encoder_layers(model, n: int) -> None:
    """Freeze the first n immediate child modules of the encoder (0 = none)."""
    if n <= 0:
        return
    children = list(model.encoder.children())
    for child in children[:n]:
        for p in child.parameters():
            p.requires_grad = False


def transfer(*, cfg=None, window_size=None, epochs=None, holdout=None,
             save=True, verbose=True, recordings=None) -> dict:
    """recordings: optionally pass prebuilt Recordings (same window_size!) so
    repeated calls (leave-one-group-out evaluation) load the data once."""
    cfg = cfg or load_config()
    pre = resolve_path(cfg["model"]["transfer"]["pretrained"], cfg=cfg)
    if not pre.exists():
        raise RuntimeError(f"no pretrained weights at {pre}; run "
                           "`python -m model.pretrain_cwru` first")
    ckpt = torch.load(pre, map_location="cpu")
    arch = ckpt["arch"]
    ws = window_size or ckpt["window_size"]
    nc = ckpt["num_classes"]

    # GATED: raises until ZHT1 fault data exists.
    recs = (recordings if recordings is not None
            else dm.build_zht1_recordings(cfg=cfg, window_size=ws, verbose=verbose))
    groups = dm.groups_of(recs)
    held = str(holdout) if holdout is not None else groups[-1]
    train, test = dm.holdout_split(recs, held)
    if not train or not test:
        raise RuntimeError(f"empty cross-condition split for holdout '{held}' "
                           f"(groups: {groups}); need >=2 conditions")

    model = build_model(arch, window_size=ws, num_classes=nc, cfg=cfg)
    model.load_state_dict(ckpt["state_dict"])
    tr = cfg["model"]["transfer"]
    _freeze_encoder_layers(model, int(tr.get("freeze_encoder_layers", 0)))

    t = cfg["model"]["train"]
    ld_tr = dm.make_loader(train, batch_size=t["batch_size"], shuffle=True,
                           num_workers=t["num_workers"])
    ld_te = dm.make_loader(test, batch_size=t["batch_size"], num_workers=t["num_workers"])
    if verbose:
        print(f"[transfer] arch={arch} from {pre.name}; hold out '{held}' "
              f"(train {len(train)} / test {len(test)} recs)")

    best_state, _, best = train_model(
        model, ld_tr, ld_te, cfg=cfg, epochs=epochs or tr["epochs"], lr=tr["lr"],
        weight_decay=t["weight_decay"], normal_index=dm.normal_index(cfg),
        num_classes=nc, device=get_device(cfg), patience=t["early_stop_patience"],
        verbose=verbose)

    if save and best_state is not None:
        out = resolve_path("model/saved/transfer_best.pt", cfg=cfg)
        out.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"arch": arch, "window_size": ws, "num_classes": nc,
                    "state_dict": best_state, "held_out": held, "metrics": best}, out)
        if verbose:
            print(f"[transfer] saved -> {out}")
    return best


if __name__ == "__main__":
    try:
        transfer()
    except RuntimeError as e:
        print(f"[transfer] GATED: {e}")
