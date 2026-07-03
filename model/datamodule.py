"""
datamodule.py - recordings -> windows -> cross-condition train/test datasets.

THE anti-leakage rule lives here (Project Guide rule: validate across operating
conditions, NEVER a random split). Splitting is done at the RECORDING/condition
level (leave-one-group-out), then windows are gathered for the selected recordings,
so no window from a test condition ever leaks into training.

Sources:
  CWRU  -> build_cwru_recordings()      group = motor load (0-3 HP) from filename
  ZHT1  -> build_zht1_recordings()      group = config model.cross_condition.zht1_group
  synthetic -> build_synthetic_recordings()  (deterministic; for tests/verify)

ASCII-only console output.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset

from config import load_config, resolve_path
from ingestion.resample import resample_signal
from ingestion.windowing import make_windows


@dataclass
class Recording:
    windows: np.ndarray   # (n_windows, window_size) float32
    label: int            # class index
    label_name: str
    group: str            # cross-condition key (e.g. load '0' or speed '2002')
    source: str


def _reject_twin_sources(rows: list[dict], cfg: dict) -> None:
    """HARD GUARD (Phase G): synthetic digital-twin recordings are DEMO/VALIDATION
    ONLY and must never train the model. Refuse any manifest row whose OROS file
    lives under the configured twin folder (sources.twin.dir). Fails loudly."""
    from api.source_state import source_dir
    try:
        twin_dir = source_dir("twin", cfg).resolve()
    except Exception:  # noqa: BLE001  - no twin source configured -> nothing to guard
        return
    offending = []
    for r in rows:
        f = r.get("oros_file")
        if not f:
            continue
        try:
            p = Path(f).resolve()
        except Exception:  # noqa: BLE001
            continue
        if p == twin_dir or twin_dir in p.parents:
            offending.append(f)
    if offending:
        raise RuntimeError(
            "refusing to train on digital-twin (synthetic) recordings - they are "
            "demo/validation only and must never enter training. Offending files "
            f"under {twin_dir}: {offending[:5]}"
            + (" ..." if len(offending) > 5 else ""))


def _class_index(name: str, cfg: dict) -> int:
    names = cfg["classes"]["names"]
    return names.index(name)


def normal_index(cfg: dict | None = None) -> int:
    cfg = cfg or load_config()
    return cfg["classes"]["names"].index("normal")


def _windowize(signal, src_fs, cfg, window_size, stride):
    model_fs = float(cfg["resample"]["model_fs"])
    rs = resample_signal(signal, src_fs, model_fs, verbose=False)
    return make_windows(rs, window_size=window_size, stride=stride,
                        normalize=cfg["windowing"]["normalize"], verbose=False)


# --- CWRU ---------------------------------------------------------------------

def _cwru_load_group(stem: str) -> str:
    """Motor load (HP) is the trailing _N in the CWRU filename, e.g. IR007_2 -> '2'."""
    tail = stem.rsplit("_", 1)
    return tail[1] if len(tail) == 2 and tail[1].isdigit() else "0"


def build_cwru_recordings(directory=None, *, cfg=None, window_size=None,
                          stride=None, max_files=None, verbose=False) -> list[Recording]:
    """Load CWRU .mat files -> windowed Recordings. group = motor load (HP)."""
    from ingestion.cwru_loader import load_cwru_file
    cfg = cfg or load_config()
    directory = Path(directory) if directory else resolve_path("paths.cwru_dir", cfg=cfg)
    window_size = window_size or int(cfg["windowing"]["window_size"])
    stride = stride or int(cfg["windowing"]["stride"])

    files = sorted(Path(directory).glob("*.mat"))
    if max_files:
        files = files[:max_files]
    recs: list[Recording] = []
    for f in files:
        cr = load_cwru_file(f, verbose=False)
        if cr.label is None:
            continue
        try:
            w = _windowize(cr.signal, cr.fs, cfg, window_size, stride)
        except ValueError:
            continue  # too short for one window
        recs.append(Recording(windows=w, label=_class_index(cr.label, cfg),
                              label_name=cr.label, group=_cwru_load_group(f.stem),
                              source=str(f)))
    if verbose:
        print(f"[datamodule] CWRU: {len(recs)} recordings from {directory}")
    return recs


# --- ZHT1 (gated on fault data) -----------------------------------------------

def build_zht1_recordings(*, cfg=None, window_size=None, stride=None,
                          csv_path=None, verbose=False) -> list[Recording]:
    """Build Recordings from the physics-labelled ZHT1 manifest.

    GATED: raises RuntimeError until the manifest contains fault classes (not just
    'normal'). group = config model.cross_condition.zht1_group (speed or load).
    """
    from ingestion.manifest import read_manifest
    from ingestion.oros_loader import load_oros
    cfg = cfg or load_config()
    window_size = window_size or int(cfg["windowing"]["window_size"])
    stride = stride or int(cfg["windowing"]["stride"])
    group_key = cfg["model"]["cross_condition"]["zht1_group"]   # 'speed' or 'load'

    rows = [r for r in read_manifest(csv_path)
            if r.get("health_state") in cfg["classes"]["names"]]
    _reject_twin_sources(rows, cfg)        # synthetic data never trains the model
    labelled_states = {r["health_state"] for r in rows}
    if not rows or labelled_states <= {"normal"}:
        raise RuntimeError(
            "ZHT1 training is gated: the manifest has no fault-class recordings yet "
            f"(found states: {labelled_states or 'none'}). Collect/label fault data "
            "per docs/DoE_matrix.md and docs/labelling_procedure.md, then retry.")

    recs: list[Recording] = []
    for r in rows:
        rec = load_oros(r["oros_file"], verbose=False)
        acc = rec.channel(cfg["routing"]["model"][0])
        w = _windowize(acc, rec.fs, cfg, window_size, stride)
        group = str(r.get("speed_rpm") if group_key == "speed" else r.get("load"))
        recs.append(Recording(windows=w, label=_class_index(r["health_state"], cfg),
                              label_name=r["health_state"], group=group,
                              source=r["oros_file"]))
    if verbose:
        print(f"[datamodule] ZHT1: {len(recs)} recordings, groups by {group_key}")
    return recs


# --- synthetic (deterministic; for tests / verify) ----------------------------

def build_synthetic_recordings(*, cfg=None, groups=("A", "B", "C"), reps=6,
                               window_size=1024, stride=512, seed=0) -> list[Recording]:
    """Class-structured signals across cross-condition groups.

    The CLASS cue is a fixed-frequency signature (group-invariant), while each GROUP
    adds a non-discriminative nuisance tone + noise level. A model must learn the
    class signatures and IGNORE the group nuisance -> leave-one-group-out should
    succeed. This exercises the cross-condition machinery on a learnable task
    (deterministic; for tests/verify, not a physical model of faults).
    """
    cfg = cfg or load_config()
    names = cfg["classes"]["names"]
    rng = np.random.default_rng(seed)
    fs = float(cfg["resample"]["model_fs"])
    n = window_size * 6
    t = np.arange(n) / fs
    recs: list[Recording] = []
    for gi, g in enumerate(groups):
        nuisance_freq = 300.0 + 60.0 * gi    # group-specific, NOT class-related
        noise = 0.2 + 0.05 * gi
        for ci, name in enumerate(names):
            class_freq = 40.0 * (ci + 1)     # FIXED across groups = the class cue
            for _ in range(reps):
                sig = (np.sin(2 * np.pi * class_freq * t)
                       + 0.7 * np.sin(2 * np.pi * 2 * class_freq * t)
                       + 0.5 * np.sin(2 * np.pi * nuisance_freq * t)
                       + noise * rng.standard_normal(n))
                w = make_windows(sig, window_size=window_size, stride=stride,
                                 normalize=cfg["windowing"]["normalize"], verbose=False)
                recs.append(Recording(windows=w.astype(np.float32), label=ci,
                                      label_name=name, group=g,
                                      source=f"synthetic/{g}/{name}"))
    return recs


# --- cross-condition splitting ------------------------------------------------

def groups_of(recordings: list[Recording]) -> list[str]:
    return sorted({r.group for r in recordings})


def holdout_split(recordings, held_value):
    """Split into (train, test): test = recordings whose group == held_value."""
    train = [r for r in recordings if r.group != held_value]
    test = [r for r in recordings if r.group == held_value]
    return train, test


def leave_one_group_out(recordings):
    """Yield (held_value, train, test) for each cross-condition group."""
    for g in groups_of(recordings):
        train, test = holdout_split(recordings, g)
        if train and test:
            yield g, train, test


# --- datasets / loaders -------------------------------------------------------

class WindowDataset(Dataset):
    def __init__(self, recordings: list[Recording]):
        if recordings:
            self.X = np.concatenate([r.windows for r in recordings], axis=0).astype(np.float32)
            self.y = np.concatenate([np.full(len(r.windows), r.label) for r in recordings])
        else:
            self.X = np.empty((0, 0), np.float32)
            self.y = np.empty((0,), np.int64)

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        return torch.from_numpy(self.X[i]).unsqueeze(0), int(self.y[i])


def make_loader(recordings, *, batch_size=64, shuffle=False, num_workers=0):
    return DataLoader(WindowDataset(recordings), batch_size=batch_size,
                      shuffle=shuffle, num_workers=num_workers)


def compute_class_weights(recordings, num_classes):
    counts = np.zeros(num_classes)
    for r in recordings:
        counts[r.label] += len(r.windows)
    counts = np.where(counts == 0, 1, counts)
    w = counts.sum() / (num_classes * counts)
    return torch.tensor(w, dtype=torch.float32)
