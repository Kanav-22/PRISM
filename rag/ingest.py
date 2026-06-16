"""
ingest.py - build the RAG vector store from the knowledge base.

Reads rag/knowledge/*.txt (component datasheets, the BEST/ZHT1 lab manual, ISO
20816 zones, vibration/maintenance handbooks), chunks them, and stores them in a
persistent ChromaDB collection. ChromaDB's built-in embedding (all-MiniLM-L6-v2,
ONNX) is used - local, free, offline after the first model download.

All paths/sizes come from config['rag'] (single source of truth).
ASCII-only console output.
"""
from __future__ import annotations

import re
from pathlib import Path

import chromadb

from config import load_config, resolve_path

# strip a leading short-id token like "bf_006|" / "maint_01|" used by some docs
_ID_PREFIX = re.compile(r"^[A-Za-z0-9_]{2,14}\|")


def chunk_text(text: str, *, max_chars: int, overlap: int) -> list[str]:
    """Group whole lines into ~max_chars chunks (no mid-word splits), with overlap.

    Leading per-line short-id prefixes (e.g. 'bf_006|') are stripped. Line-grouping
    keeps chunks clean across mixed doc formats; only a single over-long line is
    hard-split."""
    lines = []
    for raw in text.replace("\r\n", "\n").splitlines():
        s = _ID_PREFIX.sub("", raw.strip())
        if s:
            lines.append(s)

    chunks: list[str] = []
    buf = ""
    for ln in lines:
        if len(buf) + len(ln) + 1 <= max_chars:
            buf = f"{buf}\n{ln}" if buf else ln
        else:
            if buf:
                chunks.append(buf)
            if len(ln) <= max_chars:
                # start next chunk with a little overlap (tail of previous)
                tail = buf[-overlap:] if buf and overlap else ""
                buf = (tail + "\n" + ln).strip() if tail else ln
            else:  # one giant line -> hard-split
                for i in range(0, len(ln), max_chars - overlap):
                    chunks.append(ln[i:i + max_chars])
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks


def get_collection(cfg: dict | None = None, *, reset: bool = False):
    """Return the persistent ChromaDB collection (created if needed)."""
    cfg = cfg or load_config()
    rc = cfg["rag"]
    client = chromadb.PersistentClient(path=str(resolve_path("rag.chroma_path", cfg=cfg)))
    name = rc["collection"]
    if reset:
        try:
            client.delete_collection(name)
        except Exception:  # noqa: BLE001 - absent collection is fine
            pass
    return client.get_or_create_collection(name)


def build_index(*, cfg: dict | None = None, knowledge_dir=None, verbose: bool = True) -> int:
    """(Re)build the vector store from knowledge docs. Returns the chunk count."""
    cfg = cfg or load_config()
    rc = cfg["rag"]
    kdir = Path(knowledge_dir) if knowledge_dir else resolve_path("paths.knowledge_dir", cfg=cfg)
    files = sorted(
        p for pat in ("*.txt", "*.md")
        for p in Path(kdir).glob(pat)
        if p.name != ".gitkeep"
    )
    files = sorted(set(files), key=lambda p: p.name)
    if not files:
        raise RuntimeError(f"no knowledge .txt/.md files in {kdir}; add documents first")

    col = get_collection(cfg, reset=True)
    ids, docs, metas = [], [], []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        for i, ch in enumerate(chunk_text(text, max_chars=int(rc["chunk_chars"]),
                                          overlap=int(rc["chunk_overlap"]))):
            ids.append(f"{f.stem}#{i}")
            docs.append(ch)
            metas.append({"source": f.name, "chunk": i})
    # add in batches (Chroma embeds on add)
    B = 128
    for s in range(0, len(docs), B):
        col.add(ids=ids[s:s + B], documents=docs[s:s + B], metadatas=metas[s:s + B])
    if verbose:
        print(f"[rag] indexed {len(docs)} chunks from {len(files)} documents "
              f"-> collection '{rc['collection']}'")
    return len(docs)


if __name__ == "__main__":
    build_index()
