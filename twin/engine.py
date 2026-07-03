"""
twin/engine.py - the digital-twin engine (in-server background thread).

Started from the website (POST /api/twin {action:"start", condition}), the engine
emits a genuine OROS .txt into the ACTIVE twin folder immediately, then once every
`interval_seconds` (config twin.interval_seconds; 5 min default) for the chosen
condition. The watcher picks each file up exactly as it would a rig export, so the
Dashboard feed + Workbench follow-live + history all update with no extra wiring.

It keeps a decimated copy of the last acc waveform it generated so the Twin page
can plot the raw signal the twin just produced.

Mirrors the in-server watcher lifecycle (api.watcher): a daemon thread + a stop
Event, started/stopped from the FastAPI app. ASCII-only console output.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

from config import load_config
from twin.signals import CONDITIONS, synth_channels
from twin.writer import write_oros


def _decimate(sig: np.ndarray, points: int) -> list[float]:
    """Downsample `sig` to ~`points` samples, normalised to [-1, 1] for the chart."""
    sig = np.asarray(sig, dtype=float)
    n = sig.size
    if n == 0:
        return []
    if n > points:
        idx = np.linspace(0, n - 1, points).astype(int)
        sig = sig[idx]
    peak = float(np.max(np.abs(sig))) or 1.0
    return [round(float(v) / peak, 5) for v in sig]


class TwinEngine:
    """A single in-server twin source. Thread-safe; one running emission loop."""

    def __init__(self, cfg: dict | None = None,
                 on_emit: Callable[[dict], None] | None = None):
        self._cfg = cfg or load_config()
        self._on_emit = on_emit
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop: threading.Event | None = None
        # public-ish state (read under the lock via status())
        self._running = False
        self._condition = self._tcfg().get("default_condition", "normal")
        self._severity = self._tcfg().get("default_severity", "warning")
        self._load = self._tcfg().get("default_load", "none")
        self._rpm = float(self._cfg["shaft"]["rpm"])
        self._interval = float(self._tcfg().get("interval_seconds", 300))
        self._emitted = 0
        self._seq = 0
        self._last_file: str | None = None
        self._last_emit_at: float | None = None
        self._waveform: list[float] = []

    # --- config helpers --------------------------------------------------------
    def _tcfg(self) -> dict:
        return self._cfg.get("twin", {}) or {}

    def conditions(self) -> list[str]:
        return list(self._tcfg().get("conditions", CONDITIONS))

    def loads(self) -> list[str]:
        return list(self._tcfg().get("loads", ["none", "light", "heavy"]))

    def _twin_dir(self) -> Path:
        from api.source_state import source_dir
        return source_dir("twin", self._cfg)

    # --- lifecycle -------------------------------------------------------------
    def start(self, *, condition: str | None = None, rpm: float | None = None,
              severity: str | None = None, load: str | None = None,
              interval_s: float | None = None) -> dict:
        """Start (or restart) emission for `condition`. Emits one reading at once,
        then every interval. Raises ValueError on an unknown condition/load."""
        with self._lock:
            if condition is not None:
                if condition not in self.conditions():
                    raise ValueError(
                        f"unknown condition '{condition}'; choose one of {self.conditions()}")
                self._condition = condition
            if load is not None:
                if load not in self.loads():
                    raise ValueError(
                        f"unknown load '{load}'; choose one of {self.loads()}")
                self._load = load
            if rpm is not None:
                self._rpm = float(rpm)
            if severity is not None:
                self._severity = severity
            if interval_s is not None:
                self._interval = max(5.0, float(interval_s))
            # restart cleanly if already running
            self._stop_locked()
            self._stop = threading.Event()
            self._running = True
            self._thread = threading.Thread(
                target=self._loop, args=(self._stop,),
                name="prism-twin", daemon=True)
            self._thread.start()
            print(f"[twin] started: condition={self._condition} rpm={self._rpm:.0f} "
                  f"severity={self._severity} interval={self._interval:.0f}s")
            return self._status_locked()

    def stop(self) -> dict:
        with self._lock:
            self._stop_locked()
            self._running = False
            print("[twin] stopped")
            return self._status_locked()

    def _stop_locked(self) -> None:
        if self._stop is not None:
            self._stop.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            # release the lock while joining so a final _emit can't deadlock
            self._lock.release()
            try:
                t.join(timeout=2.0)
            finally:
                self._lock.acquire()
        self._thread = None
        self._stop = None

    # --- emission --------------------------------------------------------------
    def _loop(self, stop: threading.Event) -> None:
        self._emit()                       # one immediately so the UI shows life
        while not stop.wait(self._interval):
            self._emit()

    def _emit(self) -> None:
        with self._lock:
            condition, rpm = self._condition, self._rpm
            severity, load = self._severity, self._load
            self._seq += 1
            seq = self._seq
        try:
            fs = float(self._cfg["source"]["source_fs"])
            dur = float(self._tcfg().get("duration_seconds", 3.0))
            pts = int(self._tcfg().get("waveform_preview_points", 2000))
            # a fresh RNG per emit so files differ but stay reproducible-ish by seq
            rng = np.random.default_rng(seq)
            chans = synth_channels(condition, rpm, fs, severity=severity, load=load,
                                   duration_s=dur, rng=rng, cfg=self._cfg)
            d = self._twin_dir()
            d.mkdir(parents=True, exist_ok=True)
            # rpm stays parseable in the filename (_NNNNrpm_); load is for traceability
            fname = f"twin_{condition}_{load}_{int(round(rpm))}rpm_{seq:03d}.txt"
            write_oros(d / fname, chans, fs)
            with self._lock:
                self._emitted += 1
                self._last_file = fname
                self._last_emit_at = time.time()
                self._waveform = _decimate(chans["acc"], pts)
            print(f"[twin] emitted {fname} -> {d}")
        except Exception as e:  # noqa: BLE001
            print(f"[twin] ERROR emitting: {e}")
            return
        if self._on_emit is not None:
            try:
                self._on_emit(self.status())
            except Exception as e:  # noqa: BLE001
                print(f"[twin] WARNING: on_emit failed: {e}")

    # --- status ----------------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            return self._status_locked()

    def _status_locked(self) -> dict:
        return {
            "running": self._running,
            "condition": self._condition,
            "severity": self._severity,
            "load": self._load,
            "rpm": self._rpm,
            "interval_seconds": self._interval,
            "emitted": self._emitted,
            "last_file": self._last_file,
            "last_emit_at": self._last_emit_at,
            "conditions": self.conditions(),
            "loads": self.loads(),
            "waveform": list(self._waveform),
            "fs": float(self._cfg["source"]["source_fs"]),
        }
