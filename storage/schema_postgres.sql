-- PRISM_BEST - Supabase / Postgres schema (mirrors the SQLite store).
-- Apply once to a Supabase project (dashboard SQL editor, or the connector).
-- PostgresStore also creates these idempotently on first connect.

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

CREATE INDEX IF NOT EXISTS idx_recordings_session ON recordings(session_id);
CREATE INDEX IF NOT EXISTS idx_diagnoses_recording ON diagnoses(recording_id);
