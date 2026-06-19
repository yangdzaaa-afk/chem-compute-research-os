CREATE SCHEMA IF NOT EXISTS chem_compute;

CREATE TABLE IF NOT EXISTS chem_compute.provenance_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chem_compute.artifact_receipts (
    artifact_id TEXT PRIMARY KEY,
    uri TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    byte_size BIGINT NOT NULL,
    media_type TEXT NOT NULL,
    role TEXT NOT NULL,
    producing_run_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chem_compute.compute_authorizations (
    authorization_id TEXT PRIMARY KEY,
    operator TEXT NOT NULL,
    purpose TEXT NOT NULL,
    payload JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
