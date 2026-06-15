"""
intelligence package - consensus buffer, progression trend, severity (Phase 6).
Carried from V1 (logic was sound), made config-driven. Lazy re-exports (PEP 562).
"""
from importlib import import_module

_EXPORTS = {
    "ConsensusBuffer": "consensus",
    "ProgressionTracker": "progression",
    "SeverityClassifier": "severity",
    "PrismIntelligence": "orchestrator",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name in _EXPORTS:
        return getattr(import_module(f"{__name__}.{_EXPORTS[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
