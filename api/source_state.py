"""
source_state.py - runtime input-source selector (real rig vs digital twin).

The diagnosis pipeline is SOURCE-AGNOSTIC: physics -> model -> advisor -> storage
-> /ws only ever see an OROS .txt in a watched folder, never who wrote it. This
module is the one place that decides WHICH folder the watcher consumes, so the
frontend can hard-switch between the NVGate rig and the digital twin at runtime
without touching anything downstream.

config.sources:
  active: nvgate                  # startup default
  nvgate: {dir: data/zht1_incoming}
  twin:   {dir: data/twin_incoming}

The live choice is held in memory and mirrored to data/active_source.txt so a
server restart resumes the last selection. A config with no `sources` block falls
back to a single "nvgate" source pointing at paths.incoming_dir (old behaviour).

ASCII-only console output.
"""
from __future__ import annotations

import threading
from pathlib import Path

from config import get, load_config, resolve_path

_DEFAULT_STATE_REL = "data/active_source.txt"

_lock = threading.RLock()
_active: str | None = None   # in-memory cache; None = not yet resolved


def _state_file(cfg) -> Path:
    return resolve_path(get("paths.active_source_file", _DEFAULT_STATE_REL, cfg=cfg), cfg=cfg)


def available_sources(cfg=None) -> list[str]:
    """Configured source names (every sources.<name> with a dict value)."""
    cfg = cfg or load_config()
    src = cfg.get("sources", {}) or {}
    names = [k for k in src.keys() if k != "active" and isinstance(src.get(k), dict)]
    return names or ["nvgate"]


def source_dir(name: str, cfg=None) -> Path:
    """The watched folder for one source. Falls back to paths.incoming_dir when
    the source (or its dir) is not declared, so single-source configs still work."""
    cfg = cfg or load_config()
    block = (cfg.get("sources", {}) or {}).get(name)
    if isinstance(block, dict) and block.get("dir"):
        return resolve_path(block["dir"], cfg=cfg)
    return resolve_path("paths.incoming_dir", cfg=cfg)


def source_dirs(cfg=None) -> dict[str, Path]:
    cfg = cfg or load_config()
    return {n: source_dir(n, cfg) for n in available_sources(cfg)}


def _config_default(cfg) -> str:
    avail = available_sources(cfg)
    want = str((cfg.get("sources", {}) or {}).get("active", "") or "")
    return want if want in avail else avail[0]


def active_source(cfg=None) -> str:
    """The currently active source name. Resolution order on first call:
    persisted data/active_source.txt -> config sources.active -> first source."""
    global _active
    cfg = cfg or load_config()
    with _lock:
        if _active is not None:
            return _active
        avail = available_sources(cfg)
        val = None
        f = _state_file(cfg)
        try:
            if f.exists():
                val = f.read_text(encoding="utf-8").strip()
        except OSError:
            val = None
        _active = val if val in avail else _config_default(cfg)
        return _active


def active_incoming_dir(cfg=None) -> Path:
    """The folder the watcher should consume right now."""
    cfg = cfg or load_config()
    return source_dir(active_source(cfg), cfg)


def set_active_source(name: str, cfg=None, *, baseline_mark: bool = True) -> str:
    """Switch the active source (hard switch). On switch the newly-activated
    folder's existing .txt files are baseline-marked as processed so we diagnose
    only NEW readings, not a backlog. Persists the choice. Returns the new source.
    Raises ValueError on an unknown source name."""
    global _active
    cfg = cfg or load_config()
    avail = available_sources(cfg)
    if name not in avail:
        raise ValueError(f"unknown source '{name}'; choose one of {avail}")
    with _lock:
        if baseline_mark:
            _baseline_mark(source_dir(name, cfg))
        _active = name
        f = _state_file(cfg)
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            f.write_text(name, encoding="utf-8")
        except OSError as e:  # noqa: BLE001
            print(f"[source] WARNING: could not persist active source: {e}")
    return name


def _baseline_mark(d: Path) -> int:
    """Mark every .txt currently in d as already processed so a source switch
    does not replay a backlog of old recordings. Returns the count marked.
    Reuses the watcher's .processed sidecar convention (lazy import avoids a
    circular import: watcher imports this module)."""
    from api.watcher import _PROCESSED_MARK
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in d.glob("*.txt"):
        mark = f.with_suffix(f.suffix + _PROCESSED_MARK)
        if not mark.exists():
            try:
                mark.write_text("baseline (source switch)", encoding="utf-8")
                n += 1
            except OSError:
                pass
    return n


def reset() -> None:
    """Drop the in-memory cache (tests that load alternate configs use this)."""
    global _active
    with _lock:
        _active = None
