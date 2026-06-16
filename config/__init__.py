"""
config package - single entry point to the one source of truth (config.yaml).

Usage (from repo root):
    from config import load_config, get
    cfg = load_config()
    fs  = cfg["resample"]["model_fs"]
    fs  = get("resample.model_fs")          # dotted-path convenience

Cross-cutting rule #1: no magic numbers in code - read every rate, geometry
value, class, threshold, path, and channel route from here.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# config.yaml sits next to this file; the repo root is its parent's parent.
CONFIG_PATH: Path = Path(__file__).resolve().parent / "config.yaml"
REPO_ROOT: Path = CONFIG_PATH.parent.parent


def _load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from a repo-root .env into os.environ (secrets like
    GROQ_API_KEY live here, NOT in config.yaml). Real environment variables take
    precedence; the .env never overrides an already-set var. No external deps."""
    p = path or (REPO_ROOT / ".env")
    if not p.exists():
        return
    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ and val and not val.startswith("paste-"):
            os.environ[key] = val


_load_dotenv()   # run on import so any module that uses config gets the secrets


@lru_cache(maxsize=8)
def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load and cache config.yaml as a plain dict.

    Pass an explicit path to load an alternate config (e.g. in tests); the
    default is the repo's config/config.yaml.
    """
    cfg_path = Path(path) if path is not None else CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"config not found: {cfg_path}")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict):
        raise ValueError(f"config root must be a mapping, got {type(cfg).__name__}")
    return cfg


def get(dotted_key: str, default: Any = None, *, cfg: dict | None = None) -> Any:
    """Read a value by dotted path, e.g. get('resample.model_fs').

    Returns `default` if any part of the path is missing.
    """
    node: Any = cfg if cfg is not None else load_config()
    for part in dotted_key.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def resolve_path(key_or_path: str, *, cfg: dict | None = None) -> Path:
    """Resolve a path that is either a dotted config key under `paths.*`
    (e.g. 'paths.zht1_raw_dir') or a raw relative path, into an absolute Path
    anchored at the repo root.
    """
    value = get(key_or_path, default=key_or_path, cfg=cfg)
    p = Path(value)
    return p if p.is_absolute() else (REPO_ROOT / p)


__all__ = ["load_config", "get", "resolve_path", "CONFIG_PATH", "REPO_ROOT"]
