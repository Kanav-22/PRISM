"""model_only.py - run ONLY the ML model on recordings. No physics, no advisor.

This isolates the transformer so you can see what the MODEL alone predicts,
independent of the physics engine (which is what actually drives the system's
headline verdict). The model never even sees the RPM -- it reads raw windows.

Pipeline (identical to the live model pass in api/service._model_intelligence,
minus everything physics):  load acc -> resample to model_fs -> window -> softmax.

Usage (from repo root):
    python -m scripts.model_only                       # representative healthy vs defective set
    python -m scripts.model_only path\\to\\file.txt      # one file
    python -m scripts.model_only data\\zht1_raw\\zht1_2026\\defective_load2   # whole folder

ASCII-only output.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from config import load_config, resolve_path
from ingestion.oros_loader import load_oros
from ingestion.resample import resample_signal
from ingestion.windowing import make_windows

REPRESENTATIVE = [
    "data/zht1_raw/zht1_2026/healthy_noload/healthy_1500r_noload1.txt",
    "data/zht1_raw/zht1_2026/healthy_load1/healthy_1500r_load1.txt",
    "data/zht1_raw/zht1_2026/healthy_load2/healthy_1500rpm_load2.txt",
    "data/zht1_raw/zht1_2026/defective_noload/defective_1500r_noload2.txt",
    "data/zht1_raw/zht1_2026/defective_load1/defective_1500r_1_load.txt",
    "data/zht1_raw/zht1_2026/defective_load2/defective_1500r_2_load2.txt",
]


def true_label(name: str, cfg) -> str | None:
    """Map a filename to its expected MODEL class via config.zht1_label_map."""
    m = cfg["classes"]["zht1_label_map"]
    low = name.lower()
    if "healthy" in low or "normal" in low:
        return m.get("healthy", "normal")
    if "defective" in low or "defect" in low:
        return m.get("defective_bpfo", "outer_race")
    return None


def gather(args, cfg) -> list[Path]:
    if not args:
        return [resolve_path(p, cfg=cfg) for p in REPRESENTATIVE]
    out: list[Path] = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            out += [q for q in sorted(p.rglob("*.txt")) if "_superseded" not in str(q)]
        elif p.exists():
            out.append(p)
        else:
            print(f"[model-only] WARN not found: {a}")
    return out


def predict(path: Path, model, ck, dev, cfg) -> dict:
    import torch

    rec = load_oros(path, verbose=False)
    acc = rec.channel(cfg["routing"]["model"][0])
    sig = resample_signal(acc, rec.fs, float(cfg["resample"]["model_fs"]), verbose=False)
    win = make_windows(sig, window_size=ck["window_size"], stride=ck["window_size"],
                       normalize=cfg["windowing"]["normalize"], verbose=False)
    with torch.no_grad():
        t = torch.from_numpy(win).float().unsqueeze(1).to(dev)
        probs = torch.softmax(model(t)["class_logits"], dim=1).cpu().numpy()
    mean = probs.mean(axis=0)
    votes = np.bincount(probs.argmax(axis=1), minlength=mean.shape[0])
    return {"mean": mean, "pred": int(mean.argmax()), "conf": float(mean.max()),
            "n": int(len(win)), "votes": votes}


def main() -> int:
    cfg = load_config()
    classes = cfg["classes"]["names"]
    from model.serving import resolve_serve_checkpoint
    from xai.attribution import load_model

    ckpt, stage = resolve_serve_checkpoint(cfg)
    if ckpt is None:
        print("[model-only] no checkpoint found (train Stage 1/2 first)."); return 1
    model, ck, dev = load_model(ckpt, cfg=cfg)
    print(f"[model-only] checkpoint : {ckpt}  (stage={stage}, arch={ck['arch']}, "
          f"window={ck['window_size']}, device={dev})")
    print(f"[model-only] classes    : {', '.join(classes)}")
    print(f"[model-only] NOTE: model output ONLY -- physics engine is NOT consulted.\n")

    files = gather(sys.argv[1:], cfg)
    hdr = f"{'file':<40} {'true':<11} {'model_pred':<11} {'conf':>5}  " + \
          "  ".join(f"{c[:6]:>6}" for c in classes) + "  wins"
    print(hdr); print("-" * len(hdr))
    n_ok = n_lab = 0
    confusion: dict[tuple[str, str], int] = {}
    for p in files:
        try:
            r = predict(p, model, ck, dev, cfg)
        except Exception as e:  # noqa: BLE001
            print(f"{p.name[:40]:<40} ERROR {e}"); continue
        tl = true_label(p.name, cfg)
        pred = classes[r["pred"]]
        probs_s = "  ".join(f"{v:6.2f}" for v in r["mean"])
        flag = ""
        if tl is not None:
            n_lab += 1
            ok = (pred == tl); n_ok += ok
            flag = "" if ok else "   <-- MISS"
            confusion[(tl, pred)] = confusion.get((tl, pred), 0) + 1
        print(f"{p.name[:40]:<40} {str(tl or '?'):<11} {pred:<11} {r['conf']:5.2f}  "
              f"{probs_s}  {r['n']:>4}{flag}")

    if n_lab:
        print(f"\n[model-only] model-only accuracy on labelled files: "
              f"{n_ok}/{n_lab} ({100.0*n_ok/n_lab:.0f}%)")
        print("[model-only] confusion (true -> model_pred):")
        for (tl, pred), c in sorted(confusion.items()):
            mark = "ok " if tl == pred else "XX "
            print(f"   {mark} {tl:<11} -> {pred:<11} : {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
