"""
twin/writer.py - the single OROS .txt writer.

Writes a genuine OROS export: latin-1 encoded (the real files carry byte 0xB2 in
the m/s^2 unit), tab-separated with a trailing tab per row, and an intentionally
OVERSTATED Number_of_points so any reader that trusts the header instead of the
actual row count is caught (the loader trusts rows - V1 post-mortem). This is the
same writer the physics-engine fault-injection demo uses, promoted here so there
is ONE OROS writer, not a copy per caller.

ASCII-only console output.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

# physical units per channel (acc carries the squared char as a real OROS file does)
_UNITS = {"acc": "m/s\xb2", "vel": "m/s", "dis1": "m", "dis2": "m", "sync": "V"}


def write_oros(path: Path, channels: dict[str, np.ndarray], fs: float) -> None:
    """Write `channels` (name -> 1-D float array, all the same length) to `path`
    as a genuine OROS .txt at sampling frequency `fs` (Hz)."""
    path = Path(path)
    names = list(channels)
    data = np.column_stack([np.asarray(channels[k], dtype=float) for k in names])
    n = data.shape[0]
    with open(path, "w", encoding="latin-1", errors="replace") as f:
        f.write("BEGIN_HEADER\nEND_HEADER\nBEGIN_INFO\n")
        f.write(f"Sampling_frequency\t{fs:.5e}\n")
        f.write(f"Number_of_tracks\t{len(names)} \n")
        f.write(f"Number_of_points\t{n * 10} \n")          # OVERSTATED on purpose
        f.write("Track\t" + "".join(f"{i + 1} \t" for i in range(len(names))) + "\n")
        f.write("Name\t" + "\t".join(names) + "\t\n")
        f.write("Unit\t" + "\t".join(_UNITS.get(k, "") for k in names) + "\t\n")
        f.write("END_INFO\nBEGIN_DATA\n")
    # append the data fast; trailing tab per row via newline="\t\n"
    with open(path, "a", encoding="latin-1") as f:
        np.savetxt(f, data, fmt="%.5e", delimiter="\t", newline="\t\n")
        f.write("END_DATA\n")
