"""
cwru_loader.py - load CWRU bearing data (.mat) for model PRETRAINING only.

Guide 4.2: accelerometer only; use the 48 kHz DRIVE-END set (closest to 51.2 kHz,
fewest upsampling artifacts). Each CWRU .mat stores variables keyed by an
acquisition number, e.g. X097_DE_time / X097_FE_time / X097_BA_time and X097RPM.
We select the *_DE_time series (drive end), read fs/class from config, and
optionally upsample to model_fs.

ASCII-only console output.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.io as sio

from config import load_config, resolve_path
from ingestion.resample import resample_signal


@dataclass
class CwruRecording:
    signal: np.ndarray      # 1-D float32 accelerometer series
    fs: float               # sampling rate (Hz)
    rpm: float | None       # shaft RPM if present in the file, else None
    label: str | None       # PRISM class name (normal/inner_race/...) if inferable
    channel_key: str        # the .mat variable used (e.g. 'X097_DE_time')
    source: str             # file path

    @property
    def duration_s(self) -> float:
        return len(self.signal) / self.fs


def _select_channel_key(mat: dict, channel: str) -> str:
    """Find the variable key for the requested channel.

    channel 'DE' -> key ending in '_DE_time' (drive end), 'FE' -> '_FE_time',
    'BA' -> '_BA_time'. Falls back to any '*_time' key if the exact one is absent.
    """
    suffix = f"_{channel.upper()}_time"
    keys = [k for k in mat if not k.startswith("__")]
    for k in keys:
        if k.endswith(suffix):
            return k
    # fallback: any time series
    time_keys = [k for k in keys if k.endswith("_time")]
    if time_keys:
        return time_keys[0]
    raise KeyError(
        f"no '{suffix}' (or any '*_time') variable found in CWRU file; keys={keys}"
    )


def _infer_label(filename: str, class_map: dict[str, str]) -> str | None:
    """Map a CWRU filename prefix to a PRISM class name via config['cwru']
    ['class_map']. Longest prefix wins (so 'IR' beats a bare 'I')."""
    name = Path(filename).stem
    for prefix in sorted(class_map, key=len, reverse=True):
        if name.upper().startswith(prefix.upper()):
            return class_map[prefix]
    return None


def load_cwru_file(
    filepath: str | Path,
    *,
    resample_to_model_fs: bool = False,
    verbose: bool = True,
) -> CwruRecording:
    """Load one CWRU .mat file -> CwruRecording (drive-end accelerometer).

    Set resample_to_model_fs=True to upsample the series to config model_fs
    (the form used for pretraining). fs/channel/class come from config['cwru'].
    """
    filepath = Path(filepath)
    cfg = load_config()
    ccfg = cfg["cwru"]
    fs = float(ccfg["fs"])
    channel = ccfg.get("channel", "DE")

    mat = sio.loadmat(str(filepath))
    key = _select_channel_key(mat, channel)
    signal = np.asarray(mat[key], dtype=np.float32).ravel()

    # RPM is stored under a '*RPM' key when present.
    rpm = None
    for k in mat:
        if k.endswith("RPM") and not k.startswith("__"):
            try:
                rpm = float(np.asarray(mat[k]).ravel()[0])
            except (ValueError, IndexError):
                rpm = None
            break

    label = _infer_label(filepath.name, ccfg.get("class_map", {}))

    if verbose:
        print(
            f"[cwru] {filepath.name}: {len(signal):,} samples @ {fs:.0f} Hz "
            f"({len(signal) / fs:.2f}s)  key={key}  rpm={rpm}  label={label}"
        )

    if resample_to_model_fs:
        target = float(cfg["resample"]["model_fs"])
        signal = resample_signal(signal, fs, target, verbose=verbose)
        fs = target

    return CwruRecording(
        signal=signal, fs=fs, rpm=rpm, label=label, channel_key=key,
        source=str(filepath),
    )


def load_cwru_dir(
    directory: str | Path | None = None,
    *,
    resample_to_model_fs: bool = False,
    verbose: bool = False,
) -> list[CwruRecording]:
    """Load every .mat in a directory (default config paths.cwru_dir)."""
    directory = Path(directory) if directory else resolve_path("paths.cwru_dir")
    files = sorted(Path(directory).glob("*.mat"))
    if not files:
        print(f"[cwru] no .mat files found in {directory}")
        return []
    recs = [
        load_cwru_file(f, resample_to_model_fs=resample_to_model_fs, verbose=verbose)
        for f in files
    ]
    print(f"[cwru] loaded {len(recs)} CWRU files from {directory}")
    return recs


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        rec = load_cwru_file(sys.argv[1], resample_to_model_fs=True)
        print(f"[cwru] duration {rec.duration_s:.2f}s, label={rec.label}")
    else:
        print("usage: python -m ingestion.cwru_loader <file.mat>")
