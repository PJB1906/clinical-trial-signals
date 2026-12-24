-- Press releases from company news pages. The web address is the key, so the same release cannot be
-- stored twice.
CREATE TABLE IF NOT EXISTS press_releases (
    url             TEXT PRIMARY KEY,
    company         TEXT NOT NULL,
    title           TEXT NOT NULL,
    published       DATE NOT NULL,
    body            TEXT NOT NULL,
    run_id          BIGINT NOT NULL REFERENCES runs (id),
    first_seen_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS press_releases_company ON press_releases (company, published);

-- A news page has no start date: every run reads the page as it is and keeps what is new.
ALTER TABLE runs ALTER COLUMN since DROP NOT NULL;
