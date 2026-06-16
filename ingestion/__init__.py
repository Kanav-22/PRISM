"""
ingestion package - turn raw recordings into model-ready arrays.

  oros_loader   robust OROS/NVGate .txt parser (trusts actual rows, latin-1)
  cwru_loader   CWRU 48 kHz drive-end .mat loader (pretraining)
  resample      reconcile any source fs -> config model_fs (exact polyphase ratio)
  windowing     slice the model channel into normalized, time-sized windows

Top-level names (e.g. `from ingestion import load_oros`) are resolved lazily so
that `python -m ingestion.<module>` does not double-import (PEP 562).
"""
from importlib import import_module

# public name -> submodule that defines it
_EXPORTS = {
    "OrosRecording": "oros_loader", "load_oros": "oros_loader",
    "is_oros_file": "oros_loader", "ascii_safe": "oros_loader",
    "CwruRecording": "cwru_loader", "load_cwru_file": "cwru_loader",
    "load_cwru_dir": "cwru_loader",
    "resample_signal": "resample", "compute_ratio": "resample",
    "make_windows": "windowing", "window_size_for_revolutions": "windowing",
    "register_recording": "manifest", "read_manifest": "manifest",
    "rebuild_manifest_csv": "manifest", "MANIFEST_COLUMNS": "manifest",
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name in _EXPORTS:
        mod = import_module(f"{__name__}.{_EXPORTS[name]}")
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
