"""
nvgate_bridge.py - NVGate-to-PRISM file-drop bridge.

NVGate exports one OROS .txt per measurement into a folder on the lab PC.
This script watches that folder, ensures the file's name carries the shaft RPM
in the pattern PRISM expects (_NNNNrpm_), and moves it to PRISM's incoming_dir
where the watcher picks it up and runs the full physics + model pipeline.

WHY A BRIDGE INSTEAD OF POINTING incoming_dir AT NVGate'S FOLDER:
  NVGate writes the file in-place; the watcher's on_created fires before the
  write is complete, which can produce a half-read. The bridge waits for the
  file to be stable (size unchanged for daq.file_stable_wait_s seconds) before
  moving it, so PRISM only ever sees complete files.

Usage
-----
  python -m deploy.nvgate_bridge [OPTIONS]

Options
  --source DIR   NVGate export folder (overrides config daq.nvgate_export_dir)
  --dest   DIR   PRISM incoming folder (overrides config paths.incoming_dir)
  --rpm    N     Shaft speed rpm stamped into every filename that lacks it
                 (overrides config daq.default_rpm; 0 = require rpm in filename)
  --once         Scan once and exit (useful for testing; default: run forever)

Filename convention
-------------------
PRISM extracts shaft RPM from the filename via ingestion.manifest.rpm_from_filename:
  pattern:  _(NNN)r or _(NNN)rpm followed by _ or .  (case-insensitive, 3-4 digits)
  examples: _1500rpm_   _300r_   _2002RPM.

If the exported filename already matches (e.g. NVGate was configured with a
template like "%date%_%time%_%note%_1500rpm_measurement.txt"), the bridge copies
it as-is. If it does not match and --rpm / daq.default_rpm is non-zero, the
bridge prepends "_NNNNrpm" to the stem before the move. If it does not match and
rpm is 0, the file is skipped with a warning (operator must rename it manually).

ASCII-only console output.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

# Allow running from the repo root as `python -m deploy.nvgate_bridge`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import load_config, resolve_path
from ingestion.manifest import rpm_from_filename


def _is_stable(path: Path, wait_s: float, poll: float = 0.5) -> bool:
    """Return True when the file size has not changed for wait_s seconds.

    wait_s=0 means "no waiting required" -- return True immediately if the
    file exists and is non-empty.
    """
    if wait_s <= 0.0:
        try:
            return path.stat().st_size > 0
        except OSError:
            return False
    prev = -1
    stable_since = 0.0
    elapsed = 0.0
    max_total = wait_s * 20  # absolute timeout = 20x the stable window
    while elapsed < max_total:
        try:
            curr = path.stat().st_size
        except OSError:
            return False
        if curr == prev and curr > 0:
            stable_since += poll
            if stable_since >= wait_s:
                return True
        else:
            stable_since = 0.0
            prev = curr
        time.sleep(poll)
        elapsed += poll
    return False


def _dest_name(src: Path, rpm: int) -> str:
    """Return the filename to use in incoming_dir.

    If src already has an RPM token, keep the name as-is.
    Otherwise prepend _NNNNrpm to the stem.
    """
    if rpm_from_filename(src.name) is not None:
        return src.name
    stem = src.stem
    return f"{stem}_{rpm}rpm{src.suffix}"


def scan_once(source: Path, dest: Path, rpm: int, wait_s: float,
              processed: set) -> list[str]:
    """Scan source for new .txt files; move ready ones to dest. Returns moved names."""
    moved = []
    for f in sorted(source.glob("*.txt")):
        if f in processed:
            continue
        if not _is_stable(f, wait_s):
            print(f"[bridge] {f.name}: not stable yet, will retry")
            continue
        if rpm_from_filename(f.name) is None and rpm == 0:
            print(f"[bridge] WARNING: {f.name} has no rpm in filename and "
                  "daq.default_rpm is 0 -- skipping. Rename with _NNNNrpm_ or "
                  "set daq.default_rpm in config.yaml.")
            processed.add(f)
            continue
        target_name = _dest_name(f, rpm)
        target = dest / target_name
        if target.exists():
            # already there (e.g. a previous bridge run); just mark processed
            processed.add(f)
            continue
        try:
            shutil.copy2(f, target)
            processed.add(f)
            print(f"[bridge] {f.name} -> {target_name}")
            moved.append(target_name)
        except OSError as e:
            print(f"[bridge] ERROR copying {f.name}: {e}")
    return moved


def run(source: Path, dest: Path, rpm: int, wait_s: float, once: bool) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    processed: set = set()
    print(f"[bridge] source : {source}")
    print(f"[bridge] dest   : {dest}")
    print(f"[bridge] rpm    : {rpm if rpm else '(from filename)'}")
    print(f"[bridge] stable : {wait_s}s")
    print("[bridge] running -- Ctrl-C to stop" if not once else "[bridge] single scan")

    if once:
        scan_once(source, dest, rpm, wait_s, processed)
        return

    try:
        while True:
            scan_once(source, dest, rpm, wait_s, processed)
            time.sleep(2.0)
    except KeyboardInterrupt:
        print("[bridge] stopped.")


def main() -> None:
    cfg = load_config()
    daq = cfg.get("daq", {})

    p = argparse.ArgumentParser(description="NVGate-to-PRISM file-drop bridge")
    p.add_argument("--source", default=daq.get("nvgate_export_dir", ""),
                   help="NVGate export folder")
    p.add_argument("--dest", default="",
                   help="PRISM incoming folder (default: config paths.incoming_dir)")
    p.add_argument("--rpm", type=int, default=int(daq.get("default_rpm", 1500)),
                   help="Shaft RPM to stamp when missing from filename (0 = require it)")
    p.add_argument("--once", action="store_true",
                   help="Scan once and exit")
    args = p.parse_args()

    if not args.source:
        p.error("No source folder: set daq.nvgate_export_dir in config.yaml "
                "or pass --source DIR")

    source = Path(args.source)
    if not source.exists():
        p.error(f"Source folder does not exist: {source}")

    dest = Path(args.dest) if args.dest else resolve_path("paths.incoming_dir", cfg=cfg)
    wait_s = float(daq.get("file_stable_wait_s", 2.0))
    run(source, dest, args.rpm, wait_s, args.once)


if __name__ == "__main__":
    main()
