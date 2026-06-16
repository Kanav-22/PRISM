"""
register_zht1_2026.py - one-shot manifest registration for the 2026 ZHT1 lab
campaign (Task 5).

Registers every recording under data/zht1_raw/zht1_2026/{healthy,defective}_
{noload,load1,load2}/ into the manifest (SQLite source of truth + CSV mirror)
via ingestion.manifest.register_recording, which trusts ACTUAL data rows for
fs / duration / n_samples.

Metadata policy (approved Task 1 / Task 5 instructions):
  - health_state from the folder prefix: 'healthy' or 'defective_bpfo'.
  - load from the folder suffix: noload / load1 / load2.
  - rpm from the filename via rpm_from_filename (SINGLE SOURCE; a file whose
    rpm cannot be parsed is REFUSED and reported, never guessed).
  - At registration time the defective rows were provisional pending physics
    sign-off (docs/labelling_procedure.md); the BPFO label is decided there.
    (Bearing geometry was confirmed as SKF 6203 on 2026-06-14.)
  - Known campaign gaps and the duplicate 2700 rpm noload pair are flagged in
    the notes column so they survive into every downstream view.

Refuses to run against a non-empty store (no silent duplicate registration).
ASCII-only console output.

Run from the repo root:  python -m scripts.register_zht1_2026
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from config import load_config, resolve_path
from ingestion.manifest import register_recording, rpm_from_filename
from storage.store import get_store

PROVISIONAL = ("provisional: folder-derived, geometry unconfirmed -- "
               "physics sign-off required")
GAP_LOAD2 = ("campaign gap: load2 600rpm time series missing "
             "(only a freq export was delivered)")
DUP_PRIMARY = ("duplicate 2700rpm noload; possible misnamed 2400rpm -- "
               "verify via 1X physics estimate in Task 6 "
               "(campaign gap: noload 2400rpm missing)")
DUP_OTHER = ("duplicate 2700rpm noload (counterpart defective_2700rPM_noload"
             ".txt flagged as possible 2400rpm)")

FOLDERS = [  # (folder, health_state, load)
    ("healthy_noload",   "healthy",        "noload"),
    ("healthy_load1",    "healthy",        "load1"),
    ("healthy_load2",    "healthy",        "load2"),
    ("defective_noload", "defective_bpfo", "noload"),
    ("defective_load1",  "defective_bpfo", "load1"),
    ("defective_load2",  "defective_bpfo", "load2"),
]


def notes_for(fname: str, health_state: str, load: str) -> str:
    if health_state == "healthy":
        return ""
    parts = [PROVISIONAL]
    if load == "load2":
        parts.append(GAP_LOAD2)
    if fname == "defective_2700rPM_noload.txt":
        parts.append(DUP_PRIMARY)
    elif fname == "defective_2700r_noload2.txt":
        parts.append(DUP_OTHER)
    return "; ".join(parts)


def main() -> int:
    cfg = load_config()
    base = resolve_path("paths.zht1_raw_dir", cfg=cfg) / "zht1_2026"
    if not base.is_dir():
        print(f"[register] FAIL: campaign folder not found: {base}")
        return 1

    store = get_store(cfg)
    try:
        existing = store.list_recordings()
        if existing:
            print(f"[register] REFUSED: store already holds {len(existing)} "
                  "recordings -- this script is one-shot; wipe or migrate "
                  "deliberately instead of double-registering.")
            return 1

        registered, refused = [], []
        for folder, health_state, load in FOLDERS:
            d = base / folder
            files = sorted(d.glob("*.txt"))
            print(f"[register] {folder}: {len(files)} files "
                  f"(health_state={health_state}, load={load})")
            for f in files:
                rpm = rpm_from_filename(f.name)
                if rpm is None:
                    refused.append((folder, f.name, "no rpm in filename"))
                    print(f"[register]   REFUSED {f.name}: no rpm in "
                          "filename -- not guessing")
                    continue
                row = register_recording(
                    f, health_state=health_state, speed_rpm=rpm, load=load,
                    notes=notes_for(f.name, health_state, load),
                    store=store, cfg=cfg,
                )
                registered.append(row)
                flag = " [FLAGGED]" if row["notes"] and health_state != "healthy" \
                       and row["notes"] != PROVISIONAL else ""
                print(f"[register]   id={row['recording_id']:>3} "
                      f"{f.name:<38} rpm={rpm:>6.0f} fs={row['source_fs']} "
                      f"dur={row['duration_s']:.2f}s{flag}")

        # ------------------------------------------------------------ summary
        print()
        print("[register] ============ SUMMARY ============")
        print(f"[register] registered: {len(registered)}  refused: {len(refused)}")
        by = Counter((r["health_state"], r["load"]) for r in registered)
        for (hs, ld), n in sorted(by.items()):
            print(f"[register]   {hs:<15} {ld:<7} {n:>2} recordings")
        fss = Counter(r["source_fs"] for r in registered)
        print(f"[register] source_fs across all rows: "
              + ", ".join(f"{fs} Hz x{n}" for fs, n in sorted(fss.items())))
        src_fs = float(cfg["source"]["source_fs"])
        bad_fs = [r for r in registered if float(r["source_fs"]) != src_fs]
        if bad_fs:
            print(f"[register] WARNING: {len(bad_fs)} rows differ from "
                  f"config source.fs={src_fs:.0f}")
        else:
            print(f"[register] all rows match config source.fs={src_fs:.0f} -- OK")
        label_map = cfg["classes"]["zht1_label_map"]
        print(f"[register] label map (config classes.zht1_label_map): {label_map}")
        print("[register] defective labels: PROVISIONAL (geometry unconfirmed; "
              "physics sign-off pending)")
        for folder, name, why in refused:
            print(f"[register] REFUSED {folder}/{name}: {why}")
        csv_path = resolve_path("paths.manifest_csv", cfg=cfg)
        print(f"[register] CSV mirror: {csv_path}")
        return 0 if not refused else 1
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
