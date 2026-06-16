"""
rag package - cited, standards-grounded, machine-specific advice (Phase 5).

  ingest   build the ChromaDB vector store from rag/knowledge/*.txt
  advisor  consume live diagnosis numbers -> retrieve -> cited advice (pluggable LLM)

Lazy re-exports (PEP 562).
"""
from importlib import import_module

_EXPORTS = {
    "build_index": "ingest", "get_collection": "ingest", "chunk_text": "ingest",
    "advise": "advisor", "retrieve": "advisor", "build_query": "advisor",
    "diagnosis_from_physics": "advisor",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name in _EXPORTS:
        return getattr(import_module(f"{__name__}.{_EXPORTS[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
