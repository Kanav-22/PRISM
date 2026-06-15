"""
serving.py - WHICH checkpoint the live system serves (single source of truth).

The serving preference is: Stage-2 ZHT1-transferred checkpoint first
(config model.serve_checkpoint), falling back to the Stage-1 CWRU-pretrained
one (config model.transfer.pretrained) when no transfer has been run yet.
api/service.py, api/report.py (explain) and /health all resolve through here
so the served model can never diverge between endpoints.

ASCII-only console output.
"""
from __future__ import annotations

from pathlib import Path

from config import load_config, resolve_path


def resolve_serve_checkpoint(cfg: dict | None = None) -> tuple[Path | None, str | None]:
    """Return (checkpoint_path, stage) for the model the system should serve.

    stage is 'transferred' (Stage 2, ZHT1) or 'pretrained' (Stage 1, CWRU);
    (None, None) when no checkpoint exists at all.
    """
    cfg = cfg or load_config()
    mcfg = cfg["model"]
    candidates = (
        (mcfg.get("serve_checkpoint"), "transferred"),
        (mcfg["transfer"]["pretrained"], "pretrained"),
    )
    for rel, stage in candidates:
        if not rel:
            continue
        p = resolve_path(rel, cfg=cfg)
        if p.exists():
            return p, stage
    return None, None
