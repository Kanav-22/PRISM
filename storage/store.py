"""
store.py - the persistence interface (Project Guide section 6.1).

What lives where:
  * Raw .txt / processed .npy / model weights -> FILESYSTEM (not here).
  * DoE manifest + diagnosis/prediction history + session metadata -> SQLITE (here).
  * RAG embeddings -> ChromaDB (Phase 5, not here).

Design rule (section 6.1): all persistence goes behind this thin interface from
Phase 0, so switching SQLite (local) -> Postgres (hosted) is a config change, not
a rewrite. Feature code must NEVER open a database directly - use get_store().

ASCII-only console output.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import load_config, resolve_path


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- interface -----------------------------------------------------------------

class Store(ABC):
    """Backend-agnostic persistence interface.

    Three record kinds:
      session    - a lab session / acquisition context (groups recordings)
      recording  - the DoE manifest: one row per OROS recording
      diagnosis  - diagnosis / prediction history (physics or model verdicts)
    """

    # sessions ----------------------------------------------------------------
    @abstractmethod
    def add_session(self, *, name: str, rpm: float | None = None,
                    load: str | None = None, operator: str | None = None,
                    notes: str = "") -> int: ...

    @abstractmethod
    def get_session(self, session_id: int) -> dict | None: ...

    @abstractmethod
    def list_sessions(self) -> list[dict]: ...

    # recordings (DoE manifest) ----------------------------------------------
    @abstractmethod
    def add_recording(self, *, oros_file: str, health_state: str | None = None,
                      speed_rpm: float | None = None, load: str | None = None,
                      replicate: int | None = None, bearing_serial: str | None = None,
                      bearing_geometry: dict | None = None, source_fs: float | None = None,
                      duration_s: float | None = None, n_samples: int | None = None,
                      session_id: int | None = None, notes: str = "") -> int: ...

    @abstractmethod
    def get_recording(self, recording_id: int) -> dict | None: ...

    @abstractmethod
    def list_recordings(self, *, health_state: str | None = None,
                        session_id: int | None = None) -> list[dict]: ...

    @abstractmethod
    def update_recording(self, recording_id: int, **fields) -> bool:
        """Update whitelisted metadata fields (health_state, speed_rpm, load,
        replicate, bearing_serial, session_id, notes) on one manifest row.
        Measured-from-file values (source_fs, duration_s, n_samples) and
        oros_file are NOT updatable -- re-register instead. Returns True if a
        row was updated. Raises ValueError on a non-whitelisted field."""
        ...

    # diagnoses (history) -----------------------------------------------------
    @abstractmethod
    def add_diagnosis(self, *, recording_id: int | None = None, source: str = "physics",
                      verdict: str | None = None, health_index: float | None = None,
                      severity: str | None = None, shaft_rpm: float | None = None,
                      iso_zone: str | None = None, model_class: str | None = None,
                      model_confidence: float | None = None,
                      matched_peaks: list | dict | None = None, notes: str = "",
                      report: dict | None = None) -> int: ...

    @abstractmethod
    def get_diagnosis(self, diagnosis_id: int) -> dict | None: ...

    @abstractmethod
    def get_diagnosis_report(self, diagnosis_id: int) -> dict | None:
        """Return the FULL persisted web report (chart arrays, advice, ...) for one
        diagnosis, or None if the row does not exist or predates report storage.
        The blob is intentionally excluded from get/list/latest queries - it is
        ~100 KB+ per row and must only travel when explicitly requested by id."""
        ...

    @abstractmethod
    def list_diagnoses(self, recording_id: int | None = None) -> list[dict]: ...

    @abstractmethod
    def latest_diagnosis(self, recording_id: int | None = None) -> dict | None: ...

    # users + setups (accounts / multi-bearing) ------------------------------
    @abstractmethod
    def add_user(self, *, email: str, password_hash: str, salt: str,
                 display_name: str = "") -> int: ...

    @abstractmethod
    def get_user_by_email(self, email: str) -> dict | None: ...

    @abstractmethod
    def get_user(self, user_id: int) -> dict | None: ...

    @abstractmethod
    def set_active_setup(self, user_id: int, *, bearing: dict, name: str = "",
                         rpm_default: float | None = None,
                         load: str | None = None) -> int:
        """Upsert the user's single ACTIVE setup (their current bearing/context =
        the 'resume where you left off' target). Returns the setup id."""
        ...

    @abstractmethod
    def get_active_setup(self, user_id: int) -> dict | None: ...

    # lifecycle ---------------------------------------------------------------
    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# --- SQLite implementation -----------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL,
    rpm       REAL,
    load      TEXT,
    operator  TEXT,
    notes     TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recordings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER REFERENCES sessions(id),
    oros_file        TEXT NOT NULL,
    health_state     TEXT,
    speed_rpm        REAL,
    load             TEXT,
    replicate        INTEGER,
    bearing_serial   TEXT,
    bearing_geometry TEXT,           -- JSON
    source_fs        REAL,
    duration_s       REAL,
    n_samples        INTEGER,
    notes            TEXT DEFAULT '',
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagnoses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    recording_id     INTEGER REFERENCES recordings(id),
    source           TEXT NOT NULL,  -- 'physics' | 'model' | 'consensus'
    verdict          TEXT,
    health_index     REAL,
    severity         TEXT,
    shaft_rpm        REAL,
    iso_zone         TEXT,
    model_class      TEXT,
    model_confidence REAL,
    matched_peaks    TEXT,           -- JSON
    notes            TEXT DEFAULT '',
    created_at       TEXT NOT NULL,
    report_json      TEXT            -- FULL web report (charts/advice); fetched only by id
);

CREATE INDEX IF NOT EXISTS idx_recordings_session ON recordings(session_id);
CREATE INDEX IF NOT EXISTS idx_diagnoses_recording ON diagnoses(recording_id);

-- accounts / multi-bearing (frontend re-platform) -----------------------------
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,   -- pbkdf2_hmac(sha256) hex
    salt          TEXT NOT NULL,   -- per-user salt, hex
    display_name  TEXT DEFAULT '',
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_setups (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id),
    name         TEXT DEFAULT '',
    bearing_json TEXT NOT NULL,     -- {part, Nb, Bd, Pd, theta_deg, estimated, serial}
    rpm_default  REAL,
    load         TEXT,
    is_active    INTEGER DEFAULT 1, -- one active setup per user = "resume" target
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_setups_user ON user_setups(user_id);
"""


class SQLiteStore(Store):
    """SQLite-backed Store. One file, zero-config, fully offline."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            db_path = resolve_path("storage.sqlite_path")
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: FastAPI/uvicorn run endpoints in worker threads,
        # so the connection must be usable across threads. A lock serializes access.
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(_SCHEMA)
        # Idempotent migration: DBs created before the dashboard revamp lack the
        # report_json column (CREATE TABLE IF NOT EXISTS won't add it).
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(diagnoses)")}
        if "report_json" not in cols:
            self.conn.execute("ALTER TABLE diagnoses ADD COLUMN report_json TEXT")
            print(f"[store] migrated {self.db_path}: added diagnoses.report_json")
        self.conn.commit()
        self._lock = threading.RLock()

    # locked query helpers (thread-safe) --------------------------------------
    def _one(self, sql: str, params=()) -> dict | None:
        with self._lock:
            return self._row(self.conn.execute(sql, params).fetchone())

    def _all(self, sql: str, params=()) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
        return [self._row(r) for r in rows]

    # helpers -----------------------------------------------------------------
    @staticmethod
    def _row(cur_row: sqlite3.Row | None) -> dict | None:
        if cur_row is None:
            return None
        d = dict(cur_row)
        for jcol in ("bearing_geometry", "matched_peaks", "bearing_json"):
            if jcol in d and isinstance(d[jcol], str) and d[jcol]:
                try:
                    d[jcol] = json.loads(d[jcol])
                except json.JSONDecodeError:
                    pass
        return d

    def _insert(self, table: str, fields: dict[str, Any]) -> int:
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        with self._lock:
            cur = self.conn.execute(
                f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(fields.values()))
            self.conn.commit()
            return int(cur.lastrowid)

    # sessions ----------------------------------------------------------------
    def add_session(self, *, name, rpm=None, load=None, operator=None, notes="") -> int:
        return self._insert("sessions", {
            "name": name, "rpm": rpm, "load": load, "operator": operator,
            "notes": notes, "created_at": _utcnow(),
        })

    def get_session(self, session_id: int) -> dict | None:
        return self._one("SELECT * FROM sessions WHERE id = ?", (session_id,))

    def list_sessions(self) -> list[dict]:
        return self._all("SELECT * FROM sessions ORDER BY created_at DESC")

    # recordings --------------------------------------------------------------
    def add_recording(self, *, oros_file, health_state=None, speed_rpm=None, load=None,
                      replicate=None, bearing_serial=None, bearing_geometry=None,
                      source_fs=None, duration_s=None, n_samples=None,
                      session_id=None, notes="") -> int:
        return self._insert("recordings", {
            "session_id": session_id, "oros_file": oros_file,
            "health_state": health_state, "speed_rpm": speed_rpm, "load": load,
            "replicate": replicate, "bearing_serial": bearing_serial,
            "bearing_geometry": json.dumps(bearing_geometry) if bearing_geometry else None,
            "source_fs": source_fs, "duration_s": duration_s, "n_samples": n_samples,
            "notes": notes, "created_at": _utcnow(),
        })

    def get_recording(self, recording_id: int) -> dict | None:
        return self._one("SELECT * FROM recordings WHERE id = ?", (recording_id,))

    def list_recordings(self, *, health_state=None, session_id=None) -> list[dict]:
        clauses, params = [], []
        if health_state is not None:
            clauses.append("health_state = ?"); params.append(health_state)
        if session_id is not None:
            clauses.append("session_id = ?"); params.append(session_id)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._all(
            f"SELECT * FROM recordings{where} ORDER BY created_at DESC", params)

    _RECORDING_UPDATABLE = ("health_state", "speed_rpm", "load", "replicate",
                            "bearing_serial", "session_id", "notes")

    def update_recording(self, recording_id: int, **fields) -> bool:
        bad = [k for k in fields if k not in self._RECORDING_UPDATABLE]
        if bad:
            raise ValueError(
                f"update_recording: field(s) not updatable: {bad}; "
                f"allowed: {list(self._RECORDING_UPDATABLE)}")
        if not fields:
            return False
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._lock:
            cur = self.conn.execute(
                f"UPDATE recordings SET {sets} WHERE id = ?",
                (*fields.values(), recording_id))
            self.conn.commit()
            return cur.rowcount > 0

    # diagnoses ---------------------------------------------------------------
    # Explicit column list: report_json is EXCLUDED from get/list/latest so the
    # ~100 KB+ chart blob never rides along in history lists or the WS 'latest'.
    _DIAG_COLS = ("id, recording_id, source, verdict, health_index, severity, "
                  "shaft_rpm, iso_zone, model_class, model_confidence, "
                  "matched_peaks, notes, created_at")

    def add_diagnosis(self, *, recording_id=None, source="physics", verdict=None,
                      health_index=None, severity=None, shaft_rpm=None, iso_zone=None,
                      model_class=None, model_confidence=None, matched_peaks=None,
                      notes="", report=None) -> int:
        return self._insert("diagnoses", {
            "recording_id": recording_id, "source": source, "verdict": verdict,
            "health_index": health_index, "severity": severity, "shaft_rpm": shaft_rpm,
            "iso_zone": iso_zone, "model_class": model_class,
            "model_confidence": model_confidence,
            "matched_peaks": json.dumps(matched_peaks) if matched_peaks is not None else None,
            "notes": notes, "created_at": _utcnow(),
            "report_json": json.dumps(report) if report is not None else None,
        })

    def get_diagnosis(self, diagnosis_id: int) -> dict | None:
        return self._one(
            f"SELECT {self._DIAG_COLS} FROM diagnoses WHERE id = ?", (diagnosis_id,))

    def get_diagnosis_report(self, diagnosis_id: int) -> dict | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT report_json FROM diagnoses WHERE id = ?",
                (diagnosis_id,)).fetchone()
        if row is None or row["report_json"] is None:
            return None
        try:
            return json.loads(row["report_json"])
        except json.JSONDecodeError:
            return None

    def list_diagnoses(self, recording_id: int | None = None) -> list[dict]:
        if recording_id is None:
            return self._all(
                f"SELECT {self._DIAG_COLS} FROM diagnoses ORDER BY created_at DESC")
        return self._all(
            f"SELECT {self._DIAG_COLS} FROM diagnoses WHERE recording_id = ? "
            "ORDER BY created_at DESC", (recording_id,))

    def latest_diagnosis(self, recording_id: int | None = None) -> dict | None:
        if recording_id is None:
            return self._one(
                f"SELECT {self._DIAG_COLS} FROM diagnoses "
                "ORDER BY created_at DESC, id DESC LIMIT 1")
        return self._one(
            f"SELECT {self._DIAG_COLS} FROM diagnoses WHERE recording_id = ? "
            "ORDER BY created_at DESC, id DESC LIMIT 1", (recording_id,))

    # users + setups ----------------------------------------------------------
    def add_user(self, *, email, password_hash, salt, display_name="") -> int:
        return self._insert("users", {
            "email": email.strip().lower(), "password_hash": password_hash,
            "salt": salt, "display_name": display_name, "created_at": _utcnow(),
        })

    def get_user_by_email(self, email: str) -> dict | None:
        return self._one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))

    def get_user(self, user_id: int) -> dict | None:
        return self._one("SELECT * FROM users WHERE id = ?", (user_id,))

    def set_active_setup(self, user_id, *, bearing, name="", rpm_default=None, load=None) -> int:
        bj = json.dumps(bearing)
        now = _utcnow()
        with self._lock:
            cur = self.conn.execute(
                "UPDATE user_setups SET bearing_json=?, name=?, rpm_default=?, load=?, "
                "updated_at=? WHERE user_id=? AND is_active=1",
                (bj, name, rpm_default, load, now, user_id))
            if cur.rowcount == 0:
                cur = self.conn.execute(
                    "INSERT INTO user_setups (user_id, name, bearing_json, rpm_default, "
                    "load, is_active, updated_at) VALUES (?,?,?,?,?,1,?)",
                    (user_id, name, bj, rpm_default, load, now))
                sid = int(cur.lastrowid)
            else:
                sid = int(self.conn.execute(
                    "SELECT id FROM user_setups WHERE user_id=? AND is_active=1",
                    (user_id,)).fetchone()["id"])
            self.conn.commit()
            return sid

    def get_active_setup(self, user_id: int) -> dict | None:
        return self._one("SELECT * FROM user_setups WHERE user_id=? AND is_active=1 "
                         "ORDER BY updated_at DESC LIMIT 1", (user_id,))

    def close(self) -> None:
        self.conn.close()


# --- factory -------------------------------------------------------------------

def get_store(cfg: dict | None = None) -> Store:
    """Return the configured Store. Backend = PRISM_STORAGE_BACKEND env (deployment
    override, set in .env) if present, else config['storage']['backend'].

    The env override is the offline/hosted seam: config.yaml keeps 'sqlite' as the
    zero-config, offline-safe default (local dev, the offline lab PC, and the test
    suite all stay on SQLite), while a hosted box activates Postgres/Supabase by
    setting one .env line (PRISM_STORAGE_BACKEND=postgres + SUPABASE_DB_URL=...) -
    no code or committed-config edit. Either backend is the SAME Store interface,
    so feature code never changes.
    """
    import os
    cfg = cfg or load_config()
    backend = (os.environ.get("PRISM_STORAGE_BACKEND")
               or cfg["storage"]["backend"]).lower()
    if backend == "sqlite":
        return SQLiteStore(resolve_path("storage.sqlite_path", cfg=cfg))
    if backend == "postgres":
        from storage.postgres_store import PostgresStore   # lazy: needs psycopg
        # secret lives in .env (SUPABASE_DB_URL), not config.yaml
        url = cfg["storage"].get("postgres_url") or os.environ.get("SUPABASE_DB_URL")
        return PostgresStore(url)
    raise ValueError(f"unknown storage backend: {backend!r}")


if __name__ == "__main__":
    # In-memory smoke test (no file written).
    s = SQLiteStore(":memory:")
    sid = s.add_session(name="smoke", rpm=2002)
    rid = s.add_recording(oros_file="x.txt", health_state="normal", session_id=sid,
                          source_fs=25600, duration_s=38.0, n_samples=974848)
    did = s.add_diagnosis(recording_id=rid, source="physics", verdict="healthy",
                          health_index=95.0, matched_peaks=[{"name": "1X", "hz": 33.4}])
    print("[store] session", sid, "recording", rid, "diagnosis", did)
    print("[store] latest:", s.latest_diagnosis(rid))
    s.close()
