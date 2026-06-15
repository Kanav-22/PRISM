"""
manifest.py - the DoE manifest: register recordings into the single source of
truth and keep a human-readable CSV mirror.

One row per recording (Project Guide section 6 / Phase 2). The authoritative store
is SQLite (via storage.get_store - relational, queryable); data/manifest.csv is a
portable, human-editable mirror used for DoE planning and quick inspection.

register_recording() is the one call the lab uses after each OROS export: it loads
the file (TRUSTING ACTUAL ROWS for source_fs / duration / n_samples), snapshots the
config bearing geometry, writes the row to SQLite, and appends it to the CSV mirror.

ASCII-only console output.
"""
from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from pathlib import Path

from config import load_config, resolve_path
from ingestion.oros_loader import load_oros

# Filename rpm pattern (Bug 3.1 fix). Matches the campaign naming, e.g.
#   healthy_300r_noload1.txt / defective_1200rpm_load1.txt /
#   20260605_142731_2002rpm_Measurement6.txt
# Case-insensitive; the 3-4 digits must sit between '_' and 'r'/'rpm' followed
# by '_' or '.', so dates, indices and other numbers never match.
RPM_FILENAME_RE = re.compile(r"_(\d{3,4})r(?:pm)?[_\.]", re.IGNORECASE)


def rpm_from_filename(name: str | Path) -> float | None:
    """Parse the shaft rpm encoded in a recording filename; None if absent.

    SINGLE SOURCE for filename-rpm parsing: api.service, the watcher path and
    the manifest registration scripts all import this; nothing re-derives the
    pattern. Callers must treat None as 'refuse and ask', NEVER substitute the
    config default rpm (that silent fallback was Bug 3.1).
    """
    m = RPM_FILENAME_RE.search(Path(name).name)
    return float(m.group(1)) if m else None

# CSV mirror schema (Phase 2). Keep aligned with storage.recordings columns.
MANIFEST_COLUMNS = [
    "recording_id", "session", "health_state", "speed_rpm", "load", "replicate",
    "bearing_serial", "oros_file", "source_fs", "duration_s", "n_samples",
    "timestamp", "notes",
]


def manifest_path(cfg: dict | None = None) -> Path:
    return resolve_path("paths.manifest_csv", cfg=cfg)


def _ensure_header(csv_path: Path) -> None:
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(MANIFEST_COLUMNS)


def _append_row(row: dict, csv_path: Path) -> None:
    _ensure_header(csv_path)
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS).writerow(
            {k: row.get(k, "") for k in MANIFEST_COLUMNS})


def read_manifest(csv_path: str | Path | None = None) -> list[dict]:
    """Read the CSV mirror into a list of row dicts."""
    p = Path(csv_path) if csv_path else manifest_path()
    if not p.exists():
        return []
    with open(p, "r", newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def register_recording(
    oros_file: str | Path,
    *,
    health_state: str | None = None,
    speed_rpm: float | None = None,
    load: str | None = None,
    replicate: int | None = None,
    bearing_serial: str | None = None,
    session_id: int | None = None,
    notes: str = "",
    store=None,
    cfg: dict | None = None,
    write_csv: bool = True,
) -> dict:
    """Register one OROS recording into the manifest (SQLite + CSV mirror).

    source_fs / duration_s / n_samples are read from the FILE (actual rows), not
    supplied by the caller. bearing geometry is snapshotted from config. Returns
    the manifest row dict (including the assigned recording_id and timestamp).
    """
    cfg = cfg or load_config()
    oros_file = str(oros_file)

    # Trust actual data: pull fs / duration / sample count from the file itself.
    rec = load_oros(oros_file, verbose=False)

    if bearing_serial is None:
        bearing_serial = cfg["bearing"].get("serial", "unknown")
    geom = {k: cfg["bearing"][k] for k in ("Nb", "Bd", "Pd", "theta_deg")}
    geom["estimated"] = cfg["bearing"].get("estimated", True)

    # storage is the source of truth
    own_store = store is None
    if own_store:
        from storage.store import get_store
        store = get_store(cfg)
    try:
        rid = store.add_recording(
            oros_file=oros_file, health_state=health_state, speed_rpm=speed_rpm,
            load=load, replicate=replicate, bearing_serial=bearing_serial,
            bearing_geometry=geom, source_fs=rec.fs, duration_s=rec.duration_s,
            n_samples=rec.n_samples, session_id=session_id, notes=notes,
        )
        stored = store.get_recording(rid)
    finally:
        if own_store:
            store.close()

    row = {
        "recording_id": rid, "session": session_id if session_id is not None else "",
        "health_state": health_state or "", "speed_rpm": speed_rpm if speed_rpm is not None else "",
        "load": load or "", "replicate": replicate if replicate is not None else "",
        "bearing_serial": bearing_serial, "oros_file": oros_file,
        "source_fs": rec.fs, "duration_s": round(rec.duration_s, 4),
        "n_samples": rec.n_samples,
        "timestamp": stored["created_at"] if stored else datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "notes": notes,
    }
    if write_csv:
        _append_row(row, manifest_path(cfg))
    return row


def rebuild_manifest_csv(store=None, csv_path: str | Path | None = None,
                         cfg: dict | None = None) -> int:
    """Rewrite the CSV mirror from SQLite (the source of truth). Returns row count."""
    cfg = cfg or load_config()
    own_store = store is None
    if own_store:
        from storage.store import get_store
        store = get_store(cfg)
    try:
        recs = store.list_recordings()
    finally:
        if own_store:
            store.close()

    p = Path(csv_path) if csv_path else manifest_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        w.writeheader()
        for r in recs:
            w.writerow({
                "recording_id": r["id"], "session": r.get("session_id") or "",
                "health_state": r.get("health_state") or "",
                "speed_rpm": r.get("speed_rpm") if r.get("speed_rpm") is not None else "",
                "load": r.get("load") or "",
                "replicate": r.get("replicate") if r.get("replicate") is not None else "",
                "bearing_serial": r.get("bearing_serial") or "",
                "oros_file": r.get("oros_file") or "",
                "source_fs": r.get("source_fs") if r.get("source_fs") is not None else "",
                "duration_s": r.get("duration_s") if r.get("duration_s") is not None else "",
                "n_samples": r.get("n_samples") if r.get("n_samples") is not None else "",
                "timestamp": r.get("created_at") or "", "notes": r.get("notes") or "",
            })
    return len(recs)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        # python -m ingestion.manifest <file.txt> <health_state> [rpm] [load] [replicate]
        a = sys.argv
        row = register_recording(
            a[1],
            health_state=a[2] if len(a) > 2 else None,
            speed_rpm=float(a[3]) if len(a) > 3 else None,
            load=a[4] if len(a) > 4 else None,
            replicate=int(a[5]) if len(a) > 5 else None,
        )
        print("[manifest] registered:", row)
    else:
        print("usage: python -m ingestion.manifest <file.txt> <health_state> "
              "[rpm] [load] [replicate]")
