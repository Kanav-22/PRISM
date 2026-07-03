"""
main.py - FastAPI service for PRISM_BEST (Phase 6).

Endpoints:
  GET  /health            service status
  GET  /config            sanitized config (rates, classes, routing)
  POST /diagnose          upload an OROS .txt -> full report (synchronous; temp file,
                          never touches the watched folder, so no upload/watch race)
  POST /upload            save an OROS .txt into the watched folder (live mode). The
                          WATCHER is the only processor of that folder (V1 race fix #12).
  GET  /diagnoses         diagnosis history (from storage)
  GET  /diagnoses/latest  most recent diagnosis
  WS   /ws                live channel: sends latest on connect + broadcasts new ones

Run:  python -m api.main   (or uvicorn api.main:app)
ASCII-only console output.
"""
from __future__ import annotations

import asyncio
import shutil
import tempfile
import threading

import anyio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (Body, Depends, FastAPI, File, Header, HTTPException,
                     UploadFile, WebSocket, WebSocketDisconnect)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.service import process_recording
from api.watcher import run_watcher
from config import load_config, resolve_path
from ingestion.manifest import rpm_from_filename
from storage.store import get_store
from twin.engine import TwinEngine

_FRONTEND = resolve_path("app")   # M:\PRISM_BEST\app (React console + landing page)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bug 3.2 fix: the watcher used to run as a SEPARATE PROCESS, so its
    diagnoses could never reach the in-process WebSocket ConnectionManager and
    the Monitor stayed silent. It now runs as a lifespan background thread and
    hands each processed report to the event loop via
    asyncio.run_coroutine_threadsafe(manager.broadcast(...), loop).
    Config api.watcher_in_server toggles it (tests construct TestClient without
    a context manager, so lifespan -- and the thread -- never start there)."""
    cfg = load_config()
    thread: threading.Thread | None = None
    stop = threading.Event()
    loop = asyncio.get_running_loop()

    # Digital twin (Phase G): created here so its emits can hop to THIS event loop
    # for the /ws broadcast. The engine starts idle - the website starts/stops it
    # via POST /api/twin. Available regardless of the watcher flag.
    def _on_twin_emit(status: dict) -> None:
        asyncio.run_coroutine_threadsafe(
            manager.broadcast({"event": "twin", "status": status}), loop)

    app.state.twin = TwinEngine(cfg, on_emit=_on_twin_emit)

    if bool(cfg["api"].get("watcher_in_server", False)):
        def _on_report(report: dict) -> None:
            # Unified broadcast shape (dashboard revamp Phase A): the FULL web
            # report (charts + diagnosis_id for drill-down). verdict/severity/
            # health_index stay at the TOP level, so monitor.js keeps working.
            asyncio.run_coroutine_threadsafe(
                manager.broadcast({"event": "diagnosis",
                                   "report": report.get("web") or report["diagnosis"]}),
                loop)

        thread = threading.Thread(
            target=run_watcher,
            kwargs={"cfg": cfg, "stop_event": stop, "on_report": _on_report},
            name="prism-watcher", daemon=True)
        thread.start()
        print("[api] watcher running in-server (thread prism-watcher)")
    yield
    if app.state.twin is not None:
        app.state.twin.stop()
    if thread is not None:
        stop.set()
        thread.join(timeout=float(cfg["api"]["watch_interval_seconds"]) + 1.0)


app = FastAPI(title="PRISM_BEST", version="0.6", lifespan=lifespan)
app.state.store = None        # tests may inject a temp store here
app.state.twin = None         # set by lifespan; _twin() lazily falls back for tests


@app.middleware("http")
async def _revalidate_static(request, call_next):
    """The zero-build site ships UNVERSIONED filenames (js/workbench.js, not a
    hashed bundle), so browsers heuristically cache a STALE workbench.js after a
    deploy -- new HTML loads against old JS and panels like the DSP/fusion card
    stay on their "awaiting" placeholder. Tag the site's HTML/JS/CSS `no-cache` so
    the browser revalidates against the ETag: a cheap 304 when unchanged, the fresh
    file the moment a deploy changes it. API JSON is untouched."""
    resp = await call_next(request)
    ctype = resp.headers.get("content-type", "")
    if ctype.startswith(("text/html", "text/css", "text/javascript",
                         "application/javascript")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _store():
    return app.state.store if app.state.store is not None else get_store(load_config())


_twin_fallback: TwinEngine | None = None


def _twin() -> TwinEngine:
    """The live twin engine. lifespan creates one wired to the event loop; outside
    lifespan (tests/TestClient) a no-broadcast singleton is created lazily."""
    global _twin_fallback
    if app.state.twin is not None:
        return app.state.twin
    if _twin_fallback is None:
        _twin_fallback = TwinEngine(load_config())
    return _twin_fallback


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict):
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:  # noqa: BLE001
                self.disconnect(ws)


manager = ConnectionManager()
app.state.manager = manager


def _resolve_rpm(manual_rpm: float | None, filename: str | None) -> float:
    """manual_rpm wins; else parse the filename; else refuse (Bug 3.1 fix -
    the config default rpm is never silently substituted)."""
    rpm = manual_rpm if manual_rpm is not None else rpm_from_filename(filename or "")
    if rpm is None:
        raise HTTPException(status_code=400, detail=(
            f"no rpm for '{filename}': pass manual_rpm or encode the speed in "
            "the filename (e.g. _1500rpm_ or _300r_)"))
    return float(rpm)


# --- accounts / multi-bearing helpers (auth is ADDITIVE; anonymous path uses ---
# config's bearing). A bearer token -> user_id -> their active setup's bearing,
# which overrides config.bearing for that one request only.
def _auth_uid(authorization: str | None = Header(default=None)) -> int | None:
    """Resolve the optional bearer token to a user_id (None if absent/invalid)."""
    from api.auth import verify_token
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    return verify_token(authorization[7:].strip())


def _require_uid(uid: int | None = Depends(_auth_uid)) -> int:
    if uid is None:
        raise HTTPException(status_code=401, detail="authentication required")
    return uid


def _active_bearing(store, uid: int | None) -> dict | None:
    """The logged-in user's active-setup bearing dict, or None (anonymous)."""
    if uid is None:
        return None
    setup = store.get_active_setup(uid)
    return setup.get("bearing_json") if setup else None


def _public_user(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "display_name": u.get("display_name", "")}


def _public_setup(setup: dict | None) -> dict | None:
    if not setup:
        return None
    return {"id": setup["id"], "name": setup.get("name", ""),
            "bearing": setup.get("bearing_json"),
            "rpm_default": setup.get("rpm_default"), "load": setup.get("load"),
            "updated_at": setup.get("updated_at")}


@app.post("/api/diagnose")
def api_diagnose(file: UploadFile = File(...), manual_rpm: float | None = None,
                 uid: int | None = Depends(_auth_uid)):
    """Frontend endpoint: returns the web report contract (incl. chart arrays).

    Bug 4.3 fix: plain def (not async) so FastAPI runs this CPU-heavy handler in
    the threadpool instead of blocking the event loop (which froze /ws pings and
    every other request for the duration of a diagnose). Storage is thread-safe.

    Multi-bearing: if the request is authenticated and the user has an active
    setup, that bearing OVERRIDES config.bearing for THIS request only (physics
    still reads geometry from a config-shaped block). Anonymous = config default."""
    from api.report import build_web_report
    from api.auth import cfg_with_bearing
    manual_rpm = _resolve_rpm(manual_rpm, file.filename)
    # Persist the upload (not a throwaway temp): the model card re-runs the model
    # on the file on disk via /diagnoses/{id}/explain, and history drill-down may
    # too. A deleted temp left every uploaded reading showing "model unavailable".
    uploads = resolve_path("paths.uploads_dir")
    uploads.mkdir(parents=True, exist_ok=True)
    saved = uploads / Path(file.filename).name
    with open(saved, "wb") as f:
        shutil.copyfileobj(file.file, f)
    s = _store()
    bearing = _active_bearing(s, uid)
    try:
        report = build_web_report(saved, manual_rpm=manual_rpm,
                                  cfg=cfg_with_bearing(bearing))
        # Bug 3.3 fix: persist web uploads (the same seam process_recording uses)
        # so they show in history/trend. The bearing geometry actually USED is
        # stored (config default, or the user's active-setup override). The path
        # stored is the persisted upload so the model card can re-run later.
        rid = s.add_recording(
            oros_file=str(saved), health_state=None,
            speed_rpm=report["shaft"]["rpm"], source_fs=report["fs_source"],
            duration_s=report["duration_s"], n_samples=report["n_samples"],
            bearing_geometry=report.get("geometry"))
        report["recording_id"] = rid          # stamped BEFORE persisting the blob
        did = s.add_diagnosis(
            recording_id=rid, source="physics", verdict=report["verdict"],
            health_index=report["health_index"], severity=report["severity"],
            shaft_rpm=report["shaft"]["rpm"], iso_zone=(report["iso"] or {}).get("zone"),
            matched_peaks=report["matched"][:10],
            notes=(report.get("advice", {}) or {}).get("text", "")[:500],
            report=report)                    # FULL web report -> history drill-down
        report["diagnosis_id"] = did
    finally:
        if app.state.store is None:
            s.close()
    # sync handler runs on an anyio worker thread; hop back to the event loop
    anyio.from_thread.run(manager.broadcast, {"event": "diagnosis", "report": report})
    return report


@app.post("/api/explain")
def api_explain(file: UploadFile = File(...), manual_rpm: float | None = None,
                uid: int | None = Depends(_auth_uid)):
    """Frontend endpoint (7b): model-vs-physics agreement + XAI for a recording.
    Plain def (Bug 4.3 fix): runs in the threadpool, never blocks the loop. The
    physics side honours the logged-in user's active bearing (config default if
    anonymous); the model is bearing-agnostic."""
    from api.report import build_explain
    from api.auth import cfg_with_bearing
    manual_rpm = _resolve_rpm(manual_rpm, file.filename)
    tmp = Path(tempfile.gettempdir()) / f"prism_xai_{file.filename}"
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    s = _store()
    bearing = _active_bearing(s, uid)
    if app.state.store is None:
        s.close()
    try:
        return build_explain(tmp, manual_rpm=manual_rpm, cfg=cfg_with_bearing(bearing))
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


@app.post("/api/chat")
def api_chat(question: str = Body(...), history: list | None = Body(None),
             context: dict | None = Body(None)):
    """The RAG advisor as a free-form chatbot: retrieve from the indexed knowledge
    base -> grounded, cited answer (groq backend live; offline template fallback).
    Optional `context` = the operator's current reading (verdict, matched fault
    frequencies, ISO zone, model call) -> answers become reading-specific.
    Plain def -> runs in the threadpool. Knowledge is ground truth; it never invents."""
    from rag.advisor import answer
    q = (question or "").strip()
    if not q:
        raise HTTPException(status_code=400, detail="a question is required")
    if len(q) > 1000:
        q = q[:1000]
    hist = [h for h in (history or []) if isinstance(h, dict)][-8:]
    ctx = context if isinstance(context, dict) else None
    res = answer(q, history=hist, context=ctx, cfg=load_config())
    return {
        "answer": res["answer"],
        "citations": res["citations"],
        "sources": [{"source": r["source"], "snippet": (r["text"] or "")[:240]}
                    for r in res["retrieved"]],
        "backend": res["backend"],
    }


@app.get("/health")
def health():
    cfg = load_config()
    from model.serving import resolve_serve_checkpoint
    from api.source_state import active_source
    ckpt, stage = resolve_serve_checkpoint(cfg)
    import os
    storage_backend = (os.environ.get("PRISM_STORAGE_BACKEND")
                       or cfg["storage"]["backend"]).lower()
    return {"status": "ok", "service": "PRISM_BEST", "phase": 6,
            "model_pretrained": ckpt is not None,
            "model_stage": stage,
            "advisor_backend": cfg["rag"]["llm_backend"],
            "storage_backend": storage_backend,
            "active_source": active_source(cfg),
            "classes": cfg["classes"]["names"]}


@app.get("/api/source")
def get_source():
    """The live input source: which folder the watcher is consuming right now."""
    from api.source_state import active_source, available_sources
    cfg = load_config()
    return {"active": active_source(cfg), "available": available_sources(cfg)}


@app.post("/api/source")
async def set_source(source: str = Body(..., embed=True)):
    """Hard-switch the input source between the NVGate rig and the digital twin.
    The watcher (re)binds to the chosen folder on its next scan; pre-existing
    files in that folder are baseline-marked so only NEW readings are diagnosed.
    Broadcasts the change so every connected dashboard reflects it."""
    from api.source_state import active_source, available_sources, set_active_source
    cfg = load_config()
    try:
        active = set_active_source(source, cfg)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await manager.broadcast({"event": "source", "active": active})
    return {"active": active, "available": available_sources(cfg)}


@app.get("/api/twin")
def get_twin():
    """Digital-twin engine status (running, condition, cadence, emit count, and a
    decimated preview of the raw waveform it last generated)."""
    return _twin().status()


@app.post("/api/twin")
async def set_twin(action: str = Body(..., embed=True),
                   condition: str | None = Body(None),
                   rpm: float | None = Body(None),
                   severity: str | None = Body(None),
                   load: str | None = Body(None),
                   interval_s: float | None = Body(None)):
    """Start or stop the digital twin from the website. `start` also hard-switches
    the active source to the twin (so the watcher consumes the twin folder and the
    Dashboard follows) and emits one reading immediately, then every interval.
    Broadcasts a `source` event (on start) and a `twin` status event so every
    connected client reflects the change."""
    eng = _twin()
    act = (action or "").lower()
    if act == "start":
        from api.source_state import set_active_source
        cfg = load_config()
        try:
            active = set_active_source("twin", cfg)
            status = eng.start(condition=condition, rpm=rpm, severity=severity,
                               load=load, interval_s=interval_s)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        await manager.broadcast({"event": "source", "active": active})
    elif act == "stop":
        status = eng.stop()
    else:
        raise HTTPException(status_code=400,
                            detail="action must be 'start' or 'stop'")
    await manager.broadcast({"event": "twin", "status": status})
    return status


@app.get("/config")
def get_cfg():
    cfg = load_config()
    return {"source_fs": cfg["source"]["source_fs"], "model_fs": cfg["resample"]["model_fs"],
            "classes": cfg["classes"]["names"], "routing": cfg["routing"],
            "bearing_estimated": cfg["bearing"]["estimated"]}


@app.post("/diagnose")
def diagnose_endpoint(file: UploadFile = File(...), include_model: bool = False,
                      manual_rpm: float | None = None):
    """Synchronous: process an uploaded recording and return the full report.
    Plain def (Bug 4.3 fix): runs in the threadpool, never blocks the loop."""
    manual_rpm = _resolve_rpm(manual_rpm, file.filename)
    tmp = Path(tempfile.gettempdir()) / f"prism_upload_{file.filename}"
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        report = process_recording(tmp, store=app.state.store, with_advice=True,
                                   with_model=include_model, manual_rpm=manual_rpm)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    # Unified broadcast shape (Phase A): full web report when available
    # (top-level verdict/severity/health_index preserved for monitor.js).
    anyio.from_thread.run(
        manager.broadcast,
        {"event": "diagnosis", "report": report.get("web") or report["diagnosis"]})
    return report


@app.post("/upload")
async def upload_endpoint(file: UploadFile = File(...)):
    """Live mode: ONLY save the file into the watched folder. The watcher (the sole
    processor) will pick it up - avoids the V1 upload/watch double-processing race."""
    incoming = resolve_path("paths.incoming_dir")
    incoming.mkdir(parents=True, exist_ok=True)
    dest = incoming / file.filename
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"accepted": True, "filename": file.filename,
            "note": "saved to watched folder; the watcher will process it"}


# --- accounts / multi-bearing endpoints (additive) ----------------------------
@app.post("/api/auth/signup")
def auth_signup(email: str = Body(...), password: str = Body(...),
                display_name: str = Body("")):
    email = (email or "").strip().lower()
    if "@" not in email or len(password) < 8:
        raise HTTPException(status_code=400,
                            detail="a valid email and a password of >= 8 chars are required")
    from api.auth import hash_password, issue_token
    s = _store()
    try:
        if s.get_user_by_email(email):
            raise HTTPException(status_code=409, detail="email already registered")
        ph, salt = hash_password(password)
        uid = s.add_user(email=email, password_hash=ph, salt=salt,
                         display_name=(display_name or "").strip())
        user = s.get_user(uid)
    finally:
        if app.state.store is None:
            s.close()
    return {"token": issue_token(uid), "user": _public_user(user), "setup": None}


@app.post("/api/auth/login")
def auth_login(email: str = Body(...), password: str = Body(...)):
    from api.auth import verify_password, issue_token
    s = _store()
    try:
        user = s.get_user_by_email((email or "").strip().lower())
        if not user or not verify_password(password, user["password_hash"], user["salt"]):
            raise HTTPException(status_code=401, detail="invalid email or password")
        setup = s.get_active_setup(user["id"])    # resume where they left off
    finally:
        if app.state.store is None:
            s.close()
    return {"token": issue_token(user["id"]), "user": _public_user(user),
            "setup": _public_setup(setup)}


@app.get("/api/auth/me")
def auth_me(uid: int = Depends(_require_uid)):
    s = _store()
    try:
        user = s.get_user(uid)
        if not user:
            raise HTTPException(status_code=401, detail="user not found")
        setup = s.get_active_setup(uid)
    finally:
        if app.state.store is None:
            s.close()
    return {"user": _public_user(user), "setup": _public_setup(setup)}


@app.get("/api/bearings")
def api_bearings():
    """The reference bearing catalog (config/bearings.yaml) for the picker."""
    from api.auth import bearing_catalog
    return {"bearings": bearing_catalog()}


@app.get("/api/setup")
def api_get_setup(uid: int = Depends(_require_uid)):
    s = _store()
    try:
        return {"setup": _public_setup(s.get_active_setup(uid))}
    finally:
        if app.state.store is None:
            s.close()


@app.put("/api/setup")
def api_put_setup(bearing: dict = Body(...), name: str = Body(""),
                  rpm_default: float | None = Body(None), load: str | None = Body(None),
                  uid: int = Depends(_require_uid)):
    """Set the user's active bearing setup (catalog pick or custom). Validates the
    geometry, then it becomes the per-request override + the 'resume' target."""
    from api.auth import bearing_to_config_block
    try:
        bearing_to_config_block(bearing)          # validate Nb/Bd/Pd
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    s = _store()
    try:
        s.set_active_setup(uid, bearing=bearing, name=(name or "").strip(),
                           rpm_default=rpm_default, load=load)
        return {"setup": _public_setup(s.get_active_setup(uid))}
    finally:
        if app.state.store is None:
            s.close()


@app.get("/diagnoses")
def list_diagnoses(limit: int = 20):
    s = _store()
    try:
        return {"diagnoses": s.list_diagnoses()[:limit]}
    finally:
        if app.state.store is None:
            s.close()


@app.get("/diagnoses/latest")
def latest_diagnosis():
    s = _store()
    try:
        return s.latest_diagnosis() or {"detail": "no diagnoses yet"}
    finally:
        if app.state.store is None:
            s.close()


@app.get("/diagnoses/{diagnosis_id}/report")
def diagnosis_report(diagnosis_id: int):
    """History drill-down: the FULL persisted web report for one diagnosis.
    Rows written before the dashboard revamp have no stored report -> the
    summary row is returned with available=false (honest, not a 404)."""
    s = _store()
    try:
        row = s.get_diagnosis(diagnosis_id)
        if row is None:
            raise HTTPException(status_code=404,
                                detail=f"diagnosis {diagnosis_id} not found")
        rep = s.get_diagnosis_report(diagnosis_id)
    finally:
        if app.state.store is None:
            s.close()
    if rep is None:
        return {"available": False, "summary": row,
                "detail": "full report not stored for this diagnosis "
                          "(recorded before report persistence was added)"}
    return {"available": True, "id": diagnosis_id, "report": rep}


def _resolve_recording_file(name: str) -> Path | None:
    """Locate a recording by basename when its stored path no longer resolves.

    Legacy rows (and pre-fix uploads) stored a bare filename; this recovers the
    model card for any reading whose file still lives in a known data root --
    persisted uploads, the twin folder, the rig incoming folder, or the lab raw
    tree. Bounded search (a handful of roots), so it stays cheap."""
    name = Path(name).name
    flat_roots = ["paths.uploads_dir", "sources.twin.dir",
                  "sources.nvgate.dir", "paths.incoming_dir"]
    for key in flat_roots:
        try:
            cand = resolve_path(key) / name
            if cand.exists():
                return cand
        except Exception:  # noqa: BLE001 - a missing config key is just skipped
            continue
    try:                                  # lab raw tree is nested per session
        for cand in resolve_path("paths.zht1_raw_dir").rglob(name):
            return cand
    except Exception:  # noqa: BLE001
        pass
    return None


@app.get("/diagnoses/{diagnosis_id}/explain")
def diagnosis_explain(diagnosis_id: int):
    """Model-vs-physics + XAI for an ALREADY-PROCESSED diagnosis, by re-running
    build_explain on the recording's file on disk. Lets live readings (twin or
    rig, whose OROS file persists in the watched folder) show the model card
    without re-uploading. Returns available=false when the file is gone (e.g. an
    upload processed to a temp path that was cleaned up)."""
    from api.report import build_explain
    s = _store()
    try:
        row = s.get_diagnosis(diagnosis_id)
        if row is None:
            raise HTTPException(status_code=404,
                                detail=f"diagnosis {diagnosis_id} not found")
        rec = s.get_recording(row["recording_id"]) if row.get("recording_id") else None
    finally:
        if app.state.store is None:
            s.close()
    path = Path(rec["oros_file"]) if rec and rec.get("oros_file") else None
    if path is not None and not path.exists():
        path = _resolve_recording_file(path.name)   # recover by basename if moved
    if path is None or not path.exists():
        return {"available": False, "id": diagnosis_id,
                "detail": "recording file is no longer on disk; re-upload to explain"}
    return {"available": True, "id": diagnosis_id,
            "explain": build_explain(path, manual_rpm=row.get("shaft_rpm"))}


@app.get("/api/bench")
def bench_meta():
    """Bench schematic metadata for the dashboard - straight from config (the
    single source of truth; the frontend hardcodes no channel layout)."""
    cfg = load_config()
    return {
        "rig": cfg["project"]["rig"],
        "channels": cfg["source"]["channels"],
        "routing": cfg["routing"],
        "bearing": {k: cfg["bearing"].get(k) for k in
                    ("part_number", "serial", "estimated",
                     "Nb", "Bd", "Pd", "theta_deg")},
        "iso_zones": cfg["iso_20816"]["zone_boundaries"],
        "health_thresholds": cfg["thresholds"]["health_index"],
        "classes": {"names": cfg["classes"]["names"],
                    "display": cfg["classes"]["display"]},
    }


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        s = _store()
        try:
            latest = s.latest_diagnosis()
        finally:
            if app.state.store is None:
                s.close()
        await ws.send_json({"event": "latest", "report": latest})
        while True:
            await ws.receive_text()  # keepalive; clients may ping
    except WebSocketDisconnect:
        manager.disconnect(ws)


# --- serve the frontends (mounted last so they never shadow the API) ----------
# /static hosts the marketing landing assets (app/static/landing/*); kept because
# the legacy landing (app/landing.html, /landing) depends on it. NOT the product.
if (_FRONTEND / "static").exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND / "static")), name="static")

# THE PRODUCT is the zero-build static site in website/. Re-platform cutover
# (phase W5, 2026-06-14): it is served at / AND /app. The previous React console
# (app/console/dist) is ARCHIVED -- no longer served (its source stays on disk).
# Reversible: set config api.serve_website_at_root: false to serve the React
# console at / and /console again (when it is built).
_WEBSITE = resolve_path("website")
_CONSOLE_DIST = _FRONTEND / "console" / "dist"
_WEBSITE_AT_ROOT = bool(load_config()["api"].get("serve_website_at_root", True))

# /app is a stable alias for the static site (used during the re-platform + QA).
if _WEBSITE.exists():
    app.mount("/app", StaticFiles(directory=str(_WEBSITE), html=True), name="website-app")


def _console_index() -> FileResponse | None:
    idx = _CONSOLE_DIST / "index.html"
    return FileResponse(str(idx)) if idx.exists() else None


@app.get("/landing", include_in_schema=False)
def landing():
    """Legacy marketing page (app/landing.html). Untouched by the cutover; the
    PRODUCT landing is now website/index.html, served at /."""
    page = _FRONTEND / "landing.html"
    if page.exists():
        return FileResponse(str(page))
    return {"service": "PRISM_BEST", "ui": "landing not built", "docs": "/docs"}


if _WEBSITE_AT_ROOT and _WEBSITE.exists():
    # The static site is THE product at /. Mounted LAST so every API route
    # (/health, /api/*, /diagnoses, /ws, /docs) is matched FIRST; this mount only
    # catches the site's own paths (/, /dashboard.html, /js/*, /styles/*, ...).
    app.mount("/", StaticFiles(directory=str(_WEBSITE), html=True), name="website-root")
else:
    # Cutover OFF -> serve the legacy React console at / and /console (if built).
    if (_CONSOLE_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(_CONSOLE_DIST / "assets")),
                  name="console-assets")

    @app.get("/", include_in_schema=False)
    def index():
        page = _console_index()
        if page is not None:
            return page
        return {"service": "PRISM_BEST", "ui": "frontend missing",
                "hint": "website/ not found; or build the console", "docs": "/docs"}

    @app.get("/console", include_in_schema=False)
    def console_preview():
        page = _console_index()
        if page is not None:
            return page
        return {"service": "PRISM_BEST", "ui": "console not built",
                "hint": "npm --prefix app/console run build"}


if __name__ == "__main__":
    import uvicorn
    cfg = load_config()
    uvicorn.run("api.main:app", host=cfg["api"]["host"], port=int(cfg["api"]["port"]))
