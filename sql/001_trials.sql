-- Current state of each trial: one row per trial.
CREATE TABLE IF NOT EXISTS trials (
    nct_id          TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    sponsor         TEXT,
    sponsor_class   TEXT,
    status          TEXT,
    phases          TEXT[] NOT NULL DEFAULT '{}',
    conditions      TEXT[] NOT NULL DEFAULT '{}',
    summary         TEXT,
    first_posted    DATE,
    last_updated    DATE,
    content_hash    TEXT NOT NULL,
    first_seen_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    changed_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS trials_last_updated ON trials (last_updated);
CREATE INDEX IF NOT EXISTS trials_sponsor ON trials (sponsor);

-- One row per collection run: when it ran and what it found.
CREATE TABLE IF NOT EXISTS runs (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source          TEXT NOT NULL,
    since           DATE NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    status          TEXT NOT NULL DEFAULT 'running',
    new_count       INTEGER NOT NULL DEFAULT 0,
    changed_count   INTEGER NOT NULL DEFAULT 0,
    unchanged_count INTEGER NOT NULL DEFAULT 0,
    skipped_count   INTEGER NOT NULL DEFAULT 0,
    error           TEXT
);

-- Audit trail: every version of a trial we have seen, as the API sent it.
CREATE TABLE IF NOT EXISTS trial_versions (
    nct_id          TEXT NOT NULL REFERENCES trials (nct_id),
    content_hash    TEXT NOT NULL,
    raw             JSONB NOT NULL,
    run_id          BIGINT NOT NULL REFERENCES runs (id),
    seen_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (nct_id, content_hash)
);
