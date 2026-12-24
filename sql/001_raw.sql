CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.ingestion_runs (
    mode TEXT NOT NULL,
    run_id TEXT NOT NULL,
    source_resource TEXT NOT NULL,
    source_total INTEGER NOT NULL,
    row_count INTEGER NOT NULL,
    is_sample BOOLEAN NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL,
    sha256 TEXT NOT NULL,
    manifest JSONB NOT NULL,

    PRIMARY KEY (mode, run_id)
);

CREATE TABLE IF NOT EXISTS raw.delay_records (
    mode TEXT NOT NULL,
    run_id TEXT NOT NULL,
    source_id BIGINT NOT NULL,
    payload JSONB NOT NULL,

    PRIMARY KEY (mode, run_id, source_id),

    FOREIGN KEY (mode, run_id)
        REFERENCES raw.ingestion_runs (mode, run_id)
);