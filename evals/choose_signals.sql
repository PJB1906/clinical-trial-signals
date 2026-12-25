-- How the 50 signals in signals.csv were chosen, on 25 December 2026. The 10 in blind_signals.csv
-- come at the end.
--
-- They are drawn at random within groups, so that rare kinds have a few examples as well. That is why
-- the 50 are not a normal day: on a normal day far more trials are recruiting than stopped.
-- md5 turns an id into a random-looking text. Sorting by it is random, but the same every time.
WITH kinds (kind, wanted) AS (VALUES
    ('NOT_YET_RECRUITING', 12), ('RECRUITING, just started', 4), ('RECRUITING, for longer', 4),
    ('ENROLLING_BY_INVITATION', 2), ('ACTIVE_NOT_RECRUITING', 2), ('COMPLETED', 3),
    ('TERMINATED', 2), ('SUSPENDED', 1), ('WITHDRAWN', 2)
), sorted_trials AS (
    SELECT nct_id, content_hash, status || CASE
               WHEN status <> 'RECRUITING' THEN ''
               WHEN start_date >= '2026-09-25' THEN ', just started'
               ELSE ', for longer' END AS kind
    FROM trials
), numbered_trials AS (
    SELECT *, row_number() OVER (PARTITION BY kind ORDER BY md5(nct_id)) AS place FROM sorted_trials
), chosen AS (
    SELECT nct_id AS signal, left(content_hash, 12) AS version
    FROM numbered_trials JOIN kinds USING (kind) WHERE place <= wanted
    UNION ALL
    -- Titles that differ only in their numbers are the same kind of news, such as the weekly report
    -- about bought shares. One of each kind is enough.
    (SELECT DISTINCT ON (regexp_replace(title, '[0-9.,]+', '', 'g')) url, ''
     FROM press_releases ORDER BY regexp_replace(title, '[0-9.,]+', '', 'g'), md5(url))
)
-- Mixed once more with other random numbers. The trials were chosen because their first ones are small,
-- so with the same ones all trials would come before the press releases.
SELECT signal, version, '' AS type, '' AS relevance, '' AS urgency
FROM chosen ORDER BY md5('order ' || signal);

-- For the blind test: the next ones in the same random order, so none of them is among the 50. There
-- are only trials, because all kinds of press releases that we have are already in the 50.
WITH places (kind, first, last) AS (VALUES
    ('NOT_YET_RECRUITING', 13, 16), ('RECRUITING, just started', 5, 6), ('RECRUITING, for longer', 5, 5),
    ('ACTIVE_NOT_RECRUITING', 3, 3), ('COMPLETED', 4, 4), ('TERMINATED', 3, 3)
), sorted_trials AS (
    SELECT nct_id, content_hash, status || CASE
               WHEN status <> 'RECRUITING' THEN ''
               WHEN start_date >= '2026-09-25' THEN ', just started'
               ELSE ', for longer' END AS kind
    FROM trials
), numbered_trials AS (
    SELECT *, row_number() OVER (PARTITION BY kind ORDER BY md5(nct_id)) AS place FROM sorted_trials
)
SELECT nct_id AS signal, left(content_hash, 12) AS version, '' AS type, '' AS relevance, '' AS urgency
FROM numbered_trials JOIN places USING (kind)
WHERE place BETWEEN first AND last ORDER BY md5('order ' || nct_id);
