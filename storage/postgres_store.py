"""
postgres_store.py - PostgresStore: the hosted (Supabase) backend behind the same
Store interface as SQLiteStore. Switching is a config change only
(storage.backend: postgres + storage.postgres_url), per Project Guide 6.1.

Needs `psycopg` (v3) and a Postgres URL (e.g. a Supabase connection string).
Locally we keep SQLite; this is exercised when deploying with persistent history.
Schema is created idempotently on connect; schema_postgres.sql mirrors it for
manual / Supabase-MCP provisioning.

ASCII-only console output.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Any

from config import load_config
from storage.store import Store

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY, name TEXT NOT NULL, rpm DOUBLE PRECISION,
    load TEXT, operator TEXT, notes TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recordings (
    id SERIAL PRIMARY KEY, session_id INTEGER REFERENCES sessions(id),
    oros_file TEXT NOT NULL, health_state TEXT, speed_rpm DOUBLE PRECISION, load TEXT,
    replicate INTEGER, bearing_serial TEXT, bearing_geometry TEXT,
    source_fs DOUBLE PRECISION, duration_s DOUBLE PRECISION, n_samples BIGINT,
    notes TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS diagnoses (
    id SERIAL PRIMARY KEY, recording_id INTEGER REFERENCES recordings(id),
    source TEXT NOT NULL, verdict TEXT, health_index DOUBLE PRECISION, severity TEXT,
    shaft_rpm DOUBLE PRECISION, iso_zone TEXT, model_class TEXT,
    model_confidence DOUBLE PRECISION, matched_peaks TEXT, notes TEXT DEFAULT '',
    created_at TEXT NOT NULL, report_json TEXT);
-- idempotent migration for databases created before the dashboard revamp
ALTER TABLE diagnoses ADD COLUMN IF NOT EXISTS report_json TEXT;
-- accounts / multi-bearing (frontend re-platform)
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    salt TEXT NOT NULL, display_name TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_setups (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT DEFAULT '', bearing_json TEXT NOT NULL, rpm_default DOUBLE PRECISION,
    load TEXT, is_active INTEGER DEFAULT 1, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_setups_user ON user_setups(user_id);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PostgresStore(Store):
    """Postgres/Supabase-backed Store (mirror of SQLiteStore via psycopg)."""

    def __init__(self, url: str | None = None) -> None:
        import psycopg  # imported lazily so local SQLite use needs no driver
        if url is None:
            url = load_config()["storage"]["postgres_url"]
        if not url:
            raise ValueError("storage.postgres_url is empty; set the Supabase URL")
        self.conn = psycopg.connect(url, autocommit=True)
        self._lock = threading.RLock()
        with self._lock, self.conn.cursor() as cur:
            cur.execute(_SCHEMA)

    # helpers -----------------------------------------------------------------
    @staticmethod
    def _row(cols, values) -> dict | None:
        if values is None:
            return None
        d = dict(zip(cols, values))
        for jcol in ("bearing_geometry", "matched_peaks", "bearing_json"):
            if isinstance(d.get(jcol), str) and d[jcol]:
                try:
                    d[jcol] = json.loads(d[jcol])
                except json.JSONDecodeError:
                    pass
        return d

    def _insert(self, table: str, fields: dict[str, Any]) -> int:
        cols = ", ".join(fields)
        marks = ", ".join("%s" for _ in fields)
        with self._lock, self.conn.cursor() as cur:
            cur.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks}) RETURNING id",
                        tuple(fields.values()))
            return int(cur.fetchone()[0])

    def _one(self, sql: str, params=()) -> dict | None:
        with self._lock, self.conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            cols = [c.name for c in cur.description] if cur.description else []
        return self._row(cols, row)

    def _all(self, sql: str, params=()) -> list[dict]:
        with self._lock, self.conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
            cols = [c.name for c in cur.description] if cur.description else []
        return [self._row(cols, r) for r in rows]

    # sessions ----------------------------------------------------------------
    def add_session(self, *, name, rpm=None, load=None, operator=None, notes="") -> int:
        return self._insert("sessions", {"name": name, "rpm": rpm, "load": load,
                            "operator": operator, "notes": notes, "created_at": _utcnow()})

    def get_session(self, session_id):
        return self._one("SELECT * FROM sessions WHERE id = %s", (session_id,))

    def list_sessions(self):
        return self._all("SELECT * FROM sessions ORDER BY created_at DESC")

    # recordings --------------------------------------------------------------
    def add_recording(self, *, oros_file, health_state=None, speed_rpm=None, load=None,
                      replicate=None, bearing_serial=None, bearing_geometry=None,
                      source_fs=None, duration_s=None, n_samples=None,
                      session_id=None, notes="") -> int:
        return self._insert("recordings", {
            "session_id": session_id, "oros_file": oros_file, "health_state": health_state,
            "speed_rpm": speed_rpm, "load": load, "replicate": replicate,
            "bearing_serial": bearing_serial,
            "bearing_geometry": json.dumps(bearing_geometry) if bearing_geometry else None,
            "source_fs": source_fs, "duration_s": duration_s, "n_samples": n_samples,
            "notes": notes, "created_at": _utcnow()})

    def get_recording(self, recording_id):
        return self._one("SELECT * FROM recordings WHERE id = %s", (recording_id,))

    def list_recordings(self, *, health_state=None, session_id=None):
        clauses, params = [], []
        if health_state is not None:
            clauses.append("health_state = %s"); params.append(health_state)
        if session_id is not None:
            clauses.append("session_id = %s"); params.append(session_id)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._all(f"SELECT * FROM recordings{where} ORDER BY created_at DESC", params)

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
        sets = ", ".join(f"{k} = %s" for k in fields)
        with self._lock, self.conn.cursor() as cur:
            cur.execute(f"UPDATE recordings SET {sets} WHERE id = %s",
                        (*fields.values(), recording_id))
            return cur.rowcount > 0

    # diagnoses ---------------------------------------------------------------
    # report_json EXCLUDED from get/list/latest (mirrors SQLiteStore: the blob
    # only travels via get_diagnosis_report).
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
            "report_json": json.dumps(report) if report is not None else None})

    def get_diagnosis(self, diagnosis_id):
        return self._one(
            f"SELECT {self._DIAG_COLS} FROM diagnoses WHERE id = %s", (diagnosis_id,))

    def get_diagnosis_report(self, diagnosis_id):
        with self._lock, self.conn.cursor() as cur:
            cur.execute("SELECT report_json FROM diagnoses WHERE id = %s",
                        (diagnosis_id,))
            row = cur.fetchone()
        if row is None or row[0] is None:
            return None
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return None

    def list_diagnoses(self, recording_id=None):
        if recording_id is None:
            return self._all(
                f"SELECT {self._DIAG_COLS} FROM diagnoses ORDER BY created_at DESC")
        return self._all(f"SELECT {self._DIAG_COLS} FROM diagnoses "
                         "WHERE recording_id = %s ORDER BY created_at DESC",
                         (recording_id,))

    def latest_diagnosis(self, recording_id=None):
        if recording_id is None:
            return self._one(f"SELECT {self._DIAG_COLS} FROM diagnoses "
                             "ORDER BY created_at DESC, id DESC LIMIT 1")
        return self._one(f"SELECT {self._DIAG_COLS} FROM diagnoses "
                         "WHERE recording_id = %s "
                         "ORDER BY created_at DESC, id DESC LIMIT 1", (recording_id,))

    # users + setups ----------------------------------------------------------
    def add_user(self, *, email, password_hash, salt, display_name="") -> int:
        return self._insert("users", {
            "email": email.strip().lower(), "password_hash": password_hash,
            "salt": salt, "display_name": display_name, "created_at": _utcnow()})

    def get_user_by_email(self, email: str) -> dict | None:
        return self._one("SELECT * FROM users WHERE email = %s", (email.strip().lower(),))

    def get_user(self, user_id: int) -> dict | None:
        return self._one("SELECT * FROM users WHERE id = %s", (user_id,))

    def set_active_setup(self, user_id, *, bearing, name="", rpm_default=None, load=None) -> int:
        bj = json.dumps(bearing)
        now = _utcnow()
        with self._lock, self.conn.cursor() as cur:
            cur.execute(
                "UPDATE user_setups SET bearing_json=%s, name=%s, rpm_default=%s, load=%s, "
                "updated_at=%s WHERE user_id=%s AND is_active=1",
                (bj, name, rpm_default, load, now, user_id))
            if cur.rowcount == 0:
                cur.execute(
                    "INSERT INTO user_setups (user_id, name, bearing_json, rpm_default, load, "
                    "is_active, updated_at) VALUES (%s,%s,%s,%s,%s,1,%s) RETURNING id",
                    (user_id, name, bj, rpm_default, load, now))
                return int(cur.fetchone()[0])
            cur.execute("SELECT id FROM user_setups WHERE user_id=%s AND is_active=1", (user_id,))
            return int(cur.fetchone()[0])

    def get_active_setup(self, user_id: int) -> dict | None:
        return self._one("SELECT * FROM user_setups WHERE user_id=%s AND is_active=1 "
                         "ORDER BY updated_at DESC LIMIT 1", (user_id,))

    def close(self) -> None:
        self.conn.close()
