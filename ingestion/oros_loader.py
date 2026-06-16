"""
oros_loader.py - robust parser for OROS / NVGate .txt exports from the ZHT1 rig.

Carries forward ALL of V1's hard-won fixes (Project Guide section 4.1 / post-mortem #9):

  * encoding="latin-1", errors="replace"  - the Unit line contains the squared
    char (byte 0xB2); a UTF-8 read crashes.
  * Data section is copied line-by-line into an io.StringIO buffer, skipping
    BEGIN_DATA/END_DATA and blank lines, so header/footer never reach pandas.
  * Parsed with pandas.read_csv(buf, sep="\\t", header=None, engine="c").
    (Regex separators + the python engine mis-parsed large files in V1.)
  * The header's Number_of_points PRE-WRITES an expected count and is routinely
    wrong (observed: claimed 11,643,136; file held 974,848). We TRUST THE ACTUAL
    ROW COUNT, never the header, for sample count / duration.
  * The sampling frequency IS a real DAQ setting, so we read it from the header
    (and warn if it differs from config['source']['source_fs']).
  * A trailing tab adds one empty column; we drop trailing all-NaN columns and
    verify the surviving width against the header's Number_of_tracks.

ASCII-only console output (rule: Windows cp1252 safe).

File layout:
  BEGIN_HEADER / END_HEADER
  BEGIN_INFO
    Sampling_frequency  <fs>
    Number_of_tracks    <n>
    Number_of_points    <claimed, untrustworthy>
    Name   acc  vel  dis1  dis2  Ext. sync. 2
    Unit   m/s^2 ...
  END_INFO
  BEGIN_DATA
    <tab-separated float rows>
  [END_DATA or EOF]
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from config import load_config

ENCODING = "latin-1"   # OROS files contain 0xB2 (squared); never UTF-8.

# Map the non-ASCII chars OROS emits to ASCII so console output is cp1252-safe
# (rule #4). The stored .units keep the faithful raw string; only DISPLAY is
# sanitized.
_ASCII_MAP = {"²": "^2", "³": "^3", "°": "deg",
              "µ": "u", "×": "x", "→": "->"}


def ascii_safe(text: str) -> str:
    """Return an ASCII-only version of text for console printing."""
    for bad, good in _ASCII_MAP.items():
        text = text.replace(bad, good)
    return text.encode("ascii", "replace").decode("ascii")


@dataclass
class OrosRecording:
    """One parsed OROS recording. Sample count / duration reflect ACTUAL rows."""
    data: np.ndarray                       # (n_samples, n_tracks) float32
    fs: float                              # sampling rate from header (Hz)
    channel_names: list[str]               # per-column names from header
    units: list[str]                       # per-column units from header
    n_samples: int                         # ACTUAL rows parsed (trustworthy)
    n_tracks: int                          # ACTUAL columns kept
    claimed_n_points: int                  # header's Number_of_points (FYI only)
    header_overstated: bool                # True if claim != actual
    source: str                            # file path

    @property
    def duration_s(self) -> float:
        return self.n_samples / self.fs if self.fs else 0.0

    def channel(self, name: str) -> np.ndarray:
        """Return one channel's series by header name (case-insensitive)."""
        lower = [c.lower() for c in self.channel_names]
        try:
            i = lower.index(name.lower())
        except ValueError as exc:
            raise KeyError(
                f"channel {name!r} not in {self.channel_names}"
            ) from exc
        return self.data[:, i]

    def channels(self) -> dict[str, np.ndarray]:
        """All channels as a {name: series} dict."""
        return {n: self.data[:, i] for i, n in enumerate(self.channel_names)}


# --- header --------------------------------------------------------------------

def parse_oros_header(filepath: str | Path) -> dict:
    """Read the BEGIN_INFO block. Returns a dict of header metadata.

    Trusts Sampling_frequency / Number_of_tracks / names / units from the header;
    Number_of_points is captured but flagged as untrustworthy by the data loader.
    """
    meta_raw: dict[str, list[str]] = {}
    in_info = False
    with open(filepath, "r", encoding=ENCODING, errors="replace") as f:
        for line in f:
            s = line.strip()
            if s == "BEGIN_INFO":
                in_info = True
                continue
            if s == "END_INFO":
                in_info = False
                continue
            if s == "BEGIN_DATA":
                break
            if in_info and "\t" in s:
                parts = [p.strip() for p in s.split("\t")]
                key = parts[0]
                meta_raw[key] = [v for v in parts[1:] if v != ""]

    def first(key: str, default: str) -> str:
        vals = meta_raw.get(key, [])
        return vals[0] if vals else default

    return {
        "fs": float(first("Sampling_frequency", "0")),
        "n_tracks": int(first("Number_of_tracks", "0")),
        "claimed_n_points": int(first("Number_of_points", "0")),
        "channel_names": meta_raw.get("Name", []),
        "units": meta_raw.get("Unit", []),
        "raw": meta_raw,
    }


# --- data ----------------------------------------------------------------------

def _read_data_block(filepath: str | Path) -> pd.DataFrame:
    """Copy the BEGIN_DATA..END_DATA rows into a StringIO buffer and parse them
    with the C engine. Header/footer markers and blank lines never reach pandas.
    """
    buf = io.StringIO()
    with open(filepath, "r", encoding=ENCODING, errors="replace") as f:
        in_data = False
        for line in f:
            s = line.strip()
            if not in_data:
                if s == "BEGIN_DATA":
                    in_data = True
                continue
            if s == "" or s == "END_DATA":
                continue
            buf.write(line)
    buf.seek(0)
    return pd.read_csv(buf, sep="\t", header=None, engine="c")


def _drop_trailing_nan_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Drop fully-NaN columns from the RIGHT only (the trailing-tab artifact).
    Interior all-NaN columns are kept (they would signal a real parsing problem).
    """
    while df.shape[1] > 0 and df.iloc[:, -1].isna().all():
        df = df.iloc[:, :-1]
    return df


def load_oros(filepath: str | Path, *, verbose: bool = True) -> OrosRecording:
    """Parse a full OROS .txt file into an OrosRecording.

    Sample count and duration come from the ACTUAL parsed rows, never the header.
    """
    filepath = Path(filepath)
    meta = parse_oros_header(filepath)

    df = _drop_trailing_nan_cols(_read_data_block(filepath))
    data = df.to_numpy(dtype=np.float32)
    n_samples, n_tracks = data.shape

    # Trust actual columns; reconcile with the header's declared track count.
    declared_tracks = meta["n_tracks"]
    if declared_tracks and declared_tracks != n_tracks and verbose:
        print(
            f"[oros] NOTE: header declares {declared_tracks} tracks but "
            f"{n_tracks} columns parsed; using actual columns."
        )

    # Names/units: take header values, then pad/truncate to actual column count.
    names = list(meta["channel_names"])[:n_tracks]
    names += [f"ch{i}" for i in range(len(names), n_tracks)]
    units = list(meta["units"])[:n_tracks]
    units += [""] * (n_tracks - len(units))

    fs = meta["fs"]
    if fs <= 0:
        fs = float(load_config()["source"]["source_fs"])
        if verbose:
            print(f"[oros] NOTE: no Sampling_frequency in header; "
                  f"falling back to config source_fs={fs:.0f} Hz")

    claimed = meta["claimed_n_points"]
    overstated = bool(claimed) and claimed != n_samples

    if verbose:
        cfg_fs = float(load_config()["source"]["source_fs"])
        print(
            f"[oros] {filepath.name}: {n_samples:,} samples x {n_tracks} channels "
            f"@ {fs:.0f} Hz  ({n_samples / fs:.2f}s)"
        )
        print(f"[oros]   channels: {[ascii_safe(n) for n in names]}")
        print(f"[oros]   units   : {[ascii_safe(u) for u in units]}")
        if overstated:
            print(
                f"[oros]   header Number_of_points claimed {claimed:,} but file "
                f"holds {n_samples:,} -> header NOT trusted (used actual rows)."
            )
        if abs(fs - cfg_fs) > 1.0:
            print(
                f"[oros]   NOTE: file fs={fs:.0f} Hz differs from config "
                f"source_fs={cfg_fs:.0f} Hz (mixed-rate data handled by resample)."
            )

    return OrosRecording(
        data=data,
        fs=fs,
        channel_names=names,
        units=units,
        n_samples=n_samples,
        n_tracks=n_tracks,
        claimed_n_points=claimed,
        header_overstated=overstated,
        source=str(filepath),
    )


def is_oros_file(filepath: str | Path) -> bool:
    """True if the file begins with OROS header markers."""
    try:
        with open(filepath, "r", encoding=ENCODING, errors="replace") as f:
            for line in f:
                s = line.strip()
                if s in ("BEGIN_HEADER", "BEGIN_INFO"):
                    return True
                if s:
                    return False
    except OSError:
        pass
    return False


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        rec = load_oros(sys.argv[1])
        print(f"\n[oros] summary: {rec.n_tracks} channels, {rec.fs:.0f} Hz, "
              f"{rec.duration_s:.2f}s")
    else:
        print("usage: python -m ingestion.oros_loader <file.txt>")
