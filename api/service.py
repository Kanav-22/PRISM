"""
service.py - the shared processing core behind the API and the watcher.

process_recording() runs the full engine on one OROS file:
  physics.diagnose (GROUND TRUTH) -> rag.advisor (cited advice) -> storage (history),
and optionally a model + intelligence-layer pass (best-effort, clearly labelled
because the model is CWRU-pretrained and NOT yet transferred to ZHT1).

Both the synchronous /diagnose endpoint and the live folder watcher call this one
function, so behaviour is identical and there is a single place that persists.

ASCII-only console output.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from config import load_config, resolve_path
from ingestion.manifest import rpm_from_filename
from physics.diagnose import diagnose
from rag.advisor import advise, diagnosis_from_physics
from storage.store import get_store


def _jsonable(obj):
    """Recursively convert numpy scalars/arrays so the report is JSON-safe."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


def diagnosis_to_dict(d) -> dict:
    return _jsonable({
        "source_file": Path(d.source_file).name,
        "fs_source": d.fs_source, "model_fs": d.model_fs,
        "duration_s": d.duration_s, "n_samples": d.n_samples,
        "shaft": d.shaft, "geometry": d.geometry,
        "verdict": d.verdict, "severity": d.severity, "health_index": d.health_index,
        "iso": d.iso, "orbit": d.orbit,
        "matches": d.matches[:12], "fault_families": d.fault_families,
        "findings": d.findings, "summary": d.summary,
    })


@lru_cache(maxsize=1)
def _cached_model():
    """Load the served model once (or return None if unavailable).

    Checkpoint preference lives in model/serving.py: ZHT1-transferred first,
    CWRU-pretrained fallback. Returns (model, ck, dev, stage)."""
    cfg = load_config()
    from model.serving import resolve_serve_checkpoint
    ckpt, stage = resolve_serve_checkpoint(cfg)
    if ckpt is None:
        return None
    try:
        from xai.attribution import load_model
        model, ck, dev = load_model(ckpt, cfg=cfg)
        return model, ck, dev, stage
    except Exception:  # noqa: BLE001
        return None


def _model_intelligence(path, cfg) -> dict | None:
    """Best-effort model pass + intelligence layer. The model is secondary to
    physics regardless of stage; when only the CWRU-pretrained checkpoint is
    available it is additionally INDICATIVE ONLY (domain gap). Returns None if
    the model is unavailable."""
    loaded = _cached_model()
    if loaded is None:
        return None
    try:
        import torch

        from ingestion.oros_loader import load_oros
        from ingestion.resample import resample_signal
        from ingestion.windowing import make_windows
        from intelligence.orchestrator import PrismIntelligence

        model, ck, dev, stage = loaded
        rec = load_oros(path, verbose=False)
        acc = rec.channel(cfg["routing"]["model"][0])
        sig = resample_signal(acc, rec.fs, float(cfg["resample"]["model_fs"]), verbose=False)
        windows = make_windows(sig, window_size=ck["window_size"], stride=ck["window_size"],
                               normalize=cfg["windowing"]["normalize"], verbose=False)
        intel = PrismIntelligence(cfg)
        last = None
        with torch.no_grad():
            t = torch.from_numpy(windows).unsqueeze(1).to(dev)
            probs = torch.softmax(model(t)["class_logits"], dim=1).cpu().numpy()
        for p in probs:
            last = intel.process(p)
        note = ("ZHT1-transferred model (Stage 2); physics remains authoritative."
                if stage == "transferred" else
                "INDICATIVE ONLY - CWRU-pretrained model, not yet transferred to "
                "ZHT1; physics is authoritative.")
        return _jsonable({
            "note": note, "stage": stage,
            "arch": ck["arch"], "n_windows": int(len(windows)),
            "result": last,
        })
    except Exception as e:  # noqa: BLE001
        return {"note": f"model pass unavailable: {e}"}


def process_recording(path, *, cfg=None, store=None, with_advice=True,
                      with_model=False, save=True, manual_rpm=None) -> dict:
    """Run the full engine on one OROS recording -> JSON-able report dict.

    Shaft speed (Bug 3.1 fix): manual_rpm wins; otherwise the rpm is parsed
    from the filename (ingestion.manifest.rpm_from_filename). If neither is
    available the file is REFUSED with a ValueError - the config default rpm
    is NEVER silently substituted (fault-frequency matching at a wrong speed
    produces confidently wrong diagnoses).
    """
    cfg = cfg or load_config()
    path = str(path)
    rpm = manual_rpm if manual_rpm is not None else rpm_from_filename(path)
    if rpm is None:
        raise ValueError(
            f"no rpm for '{Path(path).name}': pass manual_rpm or encode the "
            "speed in the filename (e.g. _1500rpm_ or _300r_); refusing to "
            "guess (config shaft.rpm is NOT used as a fallback)")
    rpm = float(rpm)

    d = diagnose(path, manual_rpm=rpm, cfg=cfg)
    report = {"ok": True, "engine": "physics", "diagnosis": diagnosis_to_dict(d)}

    if with_advice:
        adv = advise(diagnosis_from_physics(d), cfg=cfg)
        report["advice"] = {"text": adv["advice"], "citations": adv["citations"],
                            "backend": adv["backend"]}

    if with_model:
        mi = _model_intelligence(path, cfg)
        if mi is not None:
            report["model"] = mi

    # Full web report (chart arrays + operator summary) from the SAME diagnosis -
    # one shape everywhere: it is persisted for history drill-down and broadcast
    # over /ws. Lazy import: api.report imports from this module.
    from api.report import assemble_web_report
    web = assemble_web_report(d, path, cfg=cfg, with_advice=False,
                              advice=report.get("advice"))
    report["web"] = web

    if save:
        own = store is None
        store = store or get_store(cfg)
        try:
            rid = store.add_recording(
                oros_file=path, health_state=None, speed_rpm=d.shaft["rpm"],
                source_fs=d.fs_source, duration_s=d.duration_s, n_samples=d.n_samples)
            web["recording_id"] = rid
            did = store.add_diagnosis(
                recording_id=rid, source="physics", verdict=d.verdict,
                health_index=d.health_index, severity=d.severity,
                shaft_rpm=d.shaft["rpm"], iso_zone=(d.iso or {}).get("zone"),
                matched_peaks=d.matches[:10],
                notes=(report.get("advice", {}) or {}).get("text", "")[:500],
                report=web)
            report["recording_id"] = rid
            report["diagnosis_id"] = did
            web["diagnosis_id"] = did   # response/broadcast carry the id; the
            # persisted blob doesn't (the row is its own id)
        finally:
            if own:
                store.close()
    return report
