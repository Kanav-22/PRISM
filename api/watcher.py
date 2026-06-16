"""
watcher.py - live folder watcher (Phase 6).

Watches the ACTIVE input source's folder for new OROS .txt files and processes
each EXACTLY ONCE via api.service.process_recording (persists the diagnosis to
storage). This is the SOLE processor of the watched folder - the upload endpoint
only saves files there (V1 race fix #12: never have two processors race on the
same file).

The active source (NVGate rig vs digital twin) is resolved per scan from
api.source_state, so a runtime hard-switch (POST /api/source) just changes which
folder is consumed - the pipeline downstream is untouched.

  process_incoming_once()  -> scan + process any unprocessed files (used by tests)
  run_watcher()            -> long-running watchdog observer (real live mode)

ASCII-only console output.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from config import load_config
from api.service import process_recording
from api.source_state import active_incoming_dir, active_source, source_dirs

_PROCESSED_MARK = ".processed"   # sibling marker so a file is processed once


def _wait_for_stable(path: Path, check_interval: float = 0.5,
                     max_wait: float = 60.0) -> bool:
    """Poll until the file size stops changing (write is complete). Returns True
    if stable within max_wait seconds; False on timeout or disappearance.

    Replaces the old fixed time.sleep(0.5), which was too short for large OROS
    files (a 35 MB file at 51.2 kHz takes 1-3 s to flush over a network share).
    """
    prev = -1
    elapsed = 0.0
    while elapsed < max_wait:
        try:
            curr = path.stat().st_size
        except OSError:
            return False
        if curr == prev and curr > 0:
            return True
        prev = curr
        time.sleep(check_interval)
        elapsed += check_interval
    print(f"[watcher] WARNING: {path.name} did not stabilize in {max_wait}s; skipping.")
    return False


def _mark_path(p: Path) -> Path:
    return p.with_suffix(p.suffix + _PROCESSED_MARK)


def process_incoming_once(*, cfg=None, store=None, verbose=True,
                          on_report: Callable[[dict], None] | None = None,
                          incoming: Path | None = None) -> list[dict]:
    """Process every not-yet-processed .txt in the incoming folder. Returns reports.

    incoming: the folder to scan. Defaults to the ACTIVE source's folder
    (api.source_state); pass an explicit Path to scan a specific folder.

    on_report (Bug 3.2 fix): called with each report after it is persisted +
    marked -- the in-server watcher thread uses it to hand the report to the
    event loop for the /ws broadcast. A callback failure never un-marks or
    fails the file; it is logged and the scan continues.
    """
    cfg = cfg or load_config()
    incoming = incoming if incoming is not None else active_incoming_dir(cfg)
    incoming.mkdir(parents=True, exist_ok=True)
    reports = []
    for f in sorted(incoming.glob("*.txt")):
        mark = _mark_path(f)
        if mark.exists():
            continue
        if verbose:
            print(f"[watcher] processing {f.name}")
        try:
            rep = process_recording(f, cfg=cfg, store=store, with_advice=True)
            reports.append(rep)
            mark.write_text("ok", encoding="utf-8")  # mark processed (process once)
            if on_report is not None:
                try:
                    on_report(rep)
                except Exception as e:  # noqa: BLE001
                    print(f"[watcher] WARNING: on_report failed for {f.name}: {e}")
        except ValueError as e:
            # Bug 3.1 fix: a file with no parsable rpm is REFUSED, logged, and
            # marked so it is not retried every scan (rename the file with its
            # rpm, e.g. _1500rpm_, and drop it again to process it).
            print(f"[watcher] REFUSED {f.name}: {e}")
            mark.write_text(f"refused: {e}", encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            print(f"[watcher] ERROR processing {f.name}: {e}")
    return reports


def run_watcher(*, cfg=None, stop_event: threading.Event | None = None,
                on_report: Callable[[dict], None] | None = None) -> None:
    """Long-running watcher using watchdog; falls back to polling.

    stop_event (Bug 3.2 fix): lets the API lifespan run this on a background
    thread and stop it cleanly on shutdown. Standalone (`python -m api.watcher`)
    passes nothing and keeps the run-until-Ctrl-C behavior.
    """
    cfg = cfg or load_config()
    # Pre-create every source folder so a mid-run switch never races on mkdir.
    for d in source_dirs(cfg).values():
        d.mkdir(parents=True, exist_ok=True)
    interval = float(cfg["api"]["watch_interval_seconds"])
    stop = stop_event if stop_event is not None else threading.Event()
    cur = active_incoming_dir(cfg)
    print(f"[watcher] watching {cur} (source={active_source(cfg)}, interval {interval}s).")

    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        class _Handler(FileSystemEventHandler):
            def on_created(self, event):
                if not event.is_directory and str(event.src_path).endswith(".txt"):
                    if _wait_for_stable(Path(event.src_path)):
                        # scan the active dir (the event fired on the watched one)
                        process_incoming_once(cfg=cfg, on_report=on_report)

        def _start_observer(folder: Path) -> "Observer":
            o = Observer()
            o.schedule(_Handler(), str(folder), recursive=False)
            o.start()
            return o

        obs = _start_observer(cur)
        process_incoming_once(cfg=cfg, incoming=cur, on_report=on_report)  # catch present
        try:
            while not stop.wait(interval):
                new = active_incoming_dir(cfg)
                if new != cur:               # source hard-switched at runtime
                    obs.stop(); obs.join()
                    cur = new
                    obs = _start_observer(cur)
                    print(f"[watcher] source switched -> watching {cur} "
                          f"(source={active_source(cfg)}).")
                # Safety-net poll each interval: watchdog can miss events on a
                # network share (the lab's NVGate/twin folders are SMB mounts).
                process_incoming_once(cfg=cfg, incoming=cur, on_report=on_report)
        finally:
            obs.stop()
            obs.join()
    except ImportError:
        print("[watcher] watchdog not available; polling instead.")
        while not stop.is_set():
            process_incoming_once(cfg=cfg, on_report=on_report)
            stop.wait(interval)


if __name__ == "__main__":
    run_watcher()
