"""
storage package - persistence behind a thin interface (Project Guide 6.1).

Use get_store() everywhere; never open a database directly in feature code.
Names are resolved lazily (PEP 562) so `python -m storage.store` does not
double-import.
"""
from importlib import import_module

_EXPORTS = {"Store": "store", "SQLiteStore": "store", "get_store": "store"}
__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name in _EXPORTS:
        return getattr(import_module(f"{__name__}.{_EXPORTS[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
