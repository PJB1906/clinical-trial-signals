"""Save trials and press releases to PostgreSQL without creating duplicates."""
from datetime import date, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from signals import config

SQL_FOLDER = Path(__file__).parent.parent / "sql"


def connect() -> psycopg.Connection:
    return psycopg.connect(config.DATABASE_URL)


def create_tables() -> None:
    """Run every file in sql/ in order. Each one is safe to run again."""
    with connect() as conn:
        for file in sorted(SQL_FOLDER.glob("*.sql")):
            conn.execute(file.read_text(encoding="utf-8"))


def next_start_date(source: str, today: date) -> date:
    """Where this run should start: just before the newest data a successful run has read.

    Not the day of that run. The API can be days behind, and the days it had not published yet
    would be skipped.
    """
    with connect() as conn:
        row = conn.execute(
            "SELECT max(data_date) FROM runs WHERE source = %s AND status = 'success'",
            (source,),
        ).fetchone()
    if row[0] is None:
        return today - timedelta(days=config.FIRST_RUN_DAYS)
    return row[0] - timedelta(days=config.OVERLAP_DAYS)


def first_day(source: str) -> date | None:
    """How far our data goes back. A trial that was not updated since then is missing."""
    with connect() as conn:
        return conn.execute(
            "SELECT min(since) FROM runs WHERE source = %s AND status = 'success'", (source,)
        ).fetchone()[0]


def start_run(source: str, since: date | None) -> int:
    with connect() as conn:
        return conn.execute(
            "INSERT INTO runs (source, since) VALUES (%s, %s) RETURNING id", (source, since)
        ).fetchone()[0]


def finish_run(
    run_id: int, counts: dict, data_date: date | None = None, error: str | None = None
) -> None:
    with connect() as conn:
        conn.execute(
            """UPDATE runs SET finished_at = now(), status = %s, error = %s, data_date = %s,
                   new_count = %s, changed_count = %s, unchanged_count = %s, skipped_count = %s
               WHERE id = %s""",
            ("failed" if error else "success", error, data_date, counts["new"],
             counts["changed"], counts["unchanged"], counts["skipped"], run_id),
        )


def save_trials(trials: list[dict], run_id: int) -> dict:
    """Insert new trials, update changed ones and leave the rest alone.

    The whole page is one transaction: either all of it is saved or none of it is.
    """
    counts = {"new": 0, "changed": 0, "unchanged": 0}
    with connect() as conn:
        for trial in trials:
            result = _save_one(conn, trial, run_id)
            counts[result] += 1
    return counts


def _save_one(conn: psycopg.Connection, trial: dict, run_id: int) -> str:
    row = {**trial, "raw": Jsonb(trial["raw"]), "run_id": run_id}
    # ON CONFLICT means "this trial is already stored". It is then updated only if its
    # fingerprint is different. xmax = 0 is how PostgreSQL shows the row was just inserted.
    saved = conn.execute(
        """INSERT INTO trials (nct_id, title, sponsor, sponsor_class, status, phases, conditions,
                               summary, start_date, start_date_type, first_posted, last_updated,
                               content_hash)
           VALUES (%(nct_id)s, %(title)s, %(sponsor)s, %(sponsor_class)s, %(status)s, %(phases)s,
                   %(conditions)s, %(summary)s, %(start_date)s, %(start_date_type)s,
                   %(first_posted)s, %(last_updated)s, %(content_hash)s)
           ON CONFLICT (nct_id) DO UPDATE SET
               title = EXCLUDED.title, sponsor = EXCLUDED.sponsor,
               sponsor_class = EXCLUDED.sponsor_class, status = EXCLUDED.status,
               phases = EXCLUDED.phases, conditions = EXCLUDED.conditions,
               summary = EXCLUDED.summary, start_date = EXCLUDED.start_date,
               start_date_type = EXCLUDED.start_date_type, first_posted = EXCLUDED.first_posted,
               last_updated = EXCLUDED.last_updated, content_hash = EXCLUDED.content_hash,
               changed_at = now()
           WHERE trials.content_hash <> EXCLUDED.content_hash
           RETURNING (xmax = 0)""",
        row,
    ).fetchone()
    if saved is None:
        return "unchanged"
    conn.execute(
        """INSERT INTO trial_versions (nct_id, content_hash, raw, run_id)
           VALUES (%(nct_id)s, %(content_hash)s, %(raw)s, %(run_id)s)
           ON CONFLICT DO NOTHING""",
        row,
    )
    return "new" if saved[0] else "changed"


def stored_urls(company: str) -> set[str]:
    """The releases we already have, so that none of them is downloaded again."""
    with connect() as conn:
        rows = conn.execute("SELECT url FROM press_releases WHERE company = %s", (company,))
        return {url for (url,) in rows}


def save_release(release: dict, run_id: int) -> int:
    """Save one release and return how many rows were added: 1, or 0 if it was already there."""
    with connect() as conn:
        # Two runs at the same time can both see a release as new. The second one then does nothing.
        return conn.execute(
            """INSERT INTO press_releases (url, company, title, published, body, run_id)
               VALUES (%(url)s, %(company)s, %(title)s, %(published)s, %(body)s, %(run_id)s)
               ON CONFLICT (url) DO NOTHING""",
            {**release, "run_id": run_id},
        ).rowcount


def press_release(url: str) -> dict | None:
    with connect() as conn:
        conn.row_factory = dict_row
        return conn.execute("SELECT * FROM press_releases WHERE url = %s", (url,)).fetchone()


def trial_version(nct_id: str, version: str) -> dict | None:
    """One version of a trial, as the API sent it. The start of its fingerprint is enough."""
    with connect() as conn:
        row = conn.execute(
            "SELECT raw FROM trial_versions WHERE nct_id = %s AND starts_with(content_hash, %s)",
            (nct_id, version),
        ).fetchone()
    return row and row[0]


def unscored_signals(since: date) -> list[dict]:
    """News since this day without a score: press releases, and trials that look for people."""
    with connect() as conn:
        conn.row_factory = dict_row
        releases = conn.execute(
            """SELECT * FROM press_releases WHERE published >= %s
               AND url NOT IN (SELECT signal FROM scores) ORDER BY published DESC, url""",
            (since,),
        ).fetchall()
        # A trial is news when it is registered, or when its status changes.
        trials = conn.execute(
            """SELECT * FROM trials WHERE status IN ('NOT_YET_RECRUITING', 'RECRUITING')
               AND (first_posted >= %(since)s OR changed_at >= %(since)s AND EXISTS (
                   SELECT 1 FROM trial_versions WHERE trial_versions.nct_id = trials.nct_id AND
                   raw #>> '{protocolSection,statusModule,overallStatus}' <> trials.status))
               AND NOT EXISTS (SELECT 1 FROM scores
                               WHERE signal = nct_id AND scores.status = trials.status)
               ORDER BY first_posted DESC, nct_id""",
            {"since": since},
        ).fetchall()
    return releases + trials


def save_score(record: dict, label: dict, model: str) -> None:
    row = {**label, "signal": record.get("url") or record["nct_id"],
           "trial_status": record.get("status", ""), "model": model}
    with connect() as conn:
        conn.execute(
            """INSERT INTO scores (signal, status, type, relevance, urgency, reason, model)
               VALUES (%(signal)s, %(trial_status)s, %(type)s, %(relevance)s, %(urgency)s,
                       %(reason)s, %(model)s)
               ON CONFLICT DO NOTHING""",
            row,
        )


def top_signals(since: date, limit: int) -> list[dict]:
    """The best new signal of each company, the most urgent ones first.

    Only signals of high relevance that need a call this month. One for each company, because the
    sales team calls a company and not a trial.
    """
    with connect() as conn:
        conn.row_factory = dict_row
        return conn.execute(
            """SELECT * FROM (
                   SELECT DISTINCT ON (lower(company)) company, signal, urgency, reason,
                          scored_at::date AS scored_on
                   FROM scores JOIN (SELECT nct_id AS id, sponsor AS company FROM trials UNION ALL
                                     SELECT url, company FROM press_releases) AS sources
                               ON id = signal
                   WHERE relevance = 'high' AND urgency >= 4 AND scored_at >= %s AND company <> ''
                   ORDER BY lower(company), urgency DESC, scored_at DESC, signal DESC
               ) AS best ORDER BY urgency DESC, scored_on DESC, lower(company) LIMIT %s""",
            (since, limit),
        ).fetchall()


def all_texts() -> list[tuple[str, str, list[str], str]]:
    """Every trial and press release as (id, title, conditions, text), for the search index."""
    with connect() as conn:
        return conn.execute(
            """SELECT nct_id, title, conditions, coalesce(summary, '') FROM trials
               UNION ALL
               SELECT url, title, '{}', body FROM press_releases"""
        ).fetchall()


def stored_chunks(model: str) -> dict[str, list[str]]:
    """The chunks that are already in the index, for each text."""
    with connect() as conn:
        rows = conn.execute(
            """SELECT source_id, array_agg(text ORDER BY position) FROM chunks
               WHERE model = %s GROUP BY source_id""",
            (model,),
        )
        return dict(rows.fetchall())


def save_chunks(source_id: str, chunks: list[tuple[str, list[float]]], model: str) -> None:
    """Replace the chunks of one text. All at once, so a text is never half in the index."""
    with connect() as conn:
        # Delete first: a text that became shorter has fewer chunks than before.
        conn.execute("DELETE FROM chunks WHERE source_id = %s", (source_id,))
        for position, (text, vector) in enumerate(chunks):
            conn.execute(
                """INSERT INTO chunks (source_id, position, text, model, embedding)
                   VALUES (%s, %s, %s, %s, %s::vector)""",
                (source_id, position, text, model, str(vector)),
            )
