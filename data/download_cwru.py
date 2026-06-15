"""
download_cwru.py - fetch the CWRU 48 kHz Drive-End bearing dataset into data/cwru/.

The guide uses the 48 kHz set (48000 -> 51200 is a clean x16/15 resample to model_fs;
12 kHz would be x64/15 with more artifacts). The CWRU site serves files by numeric
ID; we save each with the descriptive name cwru_loader.py / datamodule.py expect
(prefix -> class via config.cwru.class_map; trailing _N -> motor load 0-3 HP).

File IDs: 48k Drive End Bearing Fault Data + the (48 kHz) Normal baseline.

Run from repo root:   python data/download_cwru.py
ASCII-only console output.
"""
from __future__ import annotations

import time
import urllib.request
from pathlib import Path

BASE_URL = "https://engineering.case.edu/sites/default/files/"
SAVE_DIR = Path(__file__).parent / "cwru"

# (numeric_id, save_as_name) - 48 kHz Drive End set + Normal baseline.
FILES = [
    # Normal baseline (loads 0-3 HP)
    ("97", "Normal_0.mat"), ("98", "Normal_1.mat"),
    ("99", "Normal_2.mat"), ("100", "Normal_3.mat"),
    # Inner race 0.007 / 0.014 / 0.021 in
    ("109", "IR007_0.mat"), ("110", "IR007_1.mat"), ("111", "IR007_2.mat"), ("112", "IR007_3.mat"),
    ("174", "IR014_0.mat"), ("175", "IR014_1.mat"), ("176", "IR014_2.mat"), ("177", "IR014_3.mat"),
    ("213", "IR021_0.mat"), ("214", "IR021_1.mat"), ("215", "IR021_2.mat"), ("217", "IR021_3.mat"),
    # Ball 0.007 / 0.014 / 0.021 in
    ("122", "B007_0.mat"), ("123", "B007_1.mat"), ("124", "B007_2.mat"), ("125", "B007_3.mat"),
    ("189", "B014_0.mat"), ("190", "B014_1.mat"), ("191", "B014_2.mat"), ("192", "B014_3.mat"),
    ("226", "B021_0.mat"), ("227", "B021_1.mat"), ("228", "B021_2.mat"), ("229", "B021_3.mat"),
    # Outer race @6 o'clock 0.007 / 0.014 / 0.021 in
    ("135", "OR007@6_0.mat"), ("136", "OR007@6_1.mat"), ("137", "OR007@6_2.mat"), ("138", "OR007@6_3.mat"),
    ("201", "OR014@6_0.mat"), ("202", "OR014@6_1.mat"), ("203", "OR014@6_2.mat"), ("204", "OR014@6_3.mat"),
    ("238", "OR021@6_0.mat"), ("239", "OR021@6_1.mat"), ("240", "OR021@6_2.mat"), ("241", "OR021@6_3.mat"),
]

MAX_RETRIES = 3
RETRY_DELAY = 8
DELAY_BETWEEN = 1


def _fetch(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(".tmp")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            f.write(r.read())
        tmp.rename(dest)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def download_all() -> None:
    SAVE_DIR.mkdir(parents=True, exist_ok=True)
    total = len(FILES)
    ok, failed = 0, []
    for i, (file_id, name) in enumerate(FILES, 1):
        dest = SAVE_DIR / name
        if dest.exists():
            print(f"[{i:02d}/{total}] SKIP {name} (exists)")
            ok += 1
            continue
        url = f"{BASE_URL}{file_id}.mat"
        last = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                _fetch(url, dest)
                print(f"[{i:02d}/{total}] OK   {name} ({dest.stat().st_size // 1024} KB)")
                ok += 1
                last = None
                break
            except Exception as e:  # noqa: BLE001
                last = e
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY)
        if last is not None:
            print(f"[{i:02d}/{total}] FAIL {name}: {last}")
            failed.append(name)
        else:
            time.sleep(DELAY_BETWEEN)
    print(f"\n[cwru] downloaded {ok}/{total} files into {SAVE_DIR}")
    if failed:
        print(f"[cwru] failed ({len(failed)}): {failed}")


if __name__ == "__main__":
    download_all()
