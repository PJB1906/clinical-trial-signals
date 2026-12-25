-- What the model says about a signal. A trial is scored once for each status, because a trial that
-- was planned and now looks for people is news again. A press release has no status.
CREATE TABLE IF NOT EXISTS scores (
    signal          TEXT NOT NULL,      -- a trial number, or the web address of a press release
    status          TEXT NOT NULL DEFAULT '',
    type            TEXT NOT NULL,
    relevance       TEXT NOT NULL,
    urgency         INTEGER NOT NULL,
    reason          TEXT NOT NULL,
    model           TEXT NOT NULL,
    scored_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (signal, status)
);
