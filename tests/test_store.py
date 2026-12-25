import copy
from datetime import date

from signals import clinicaltrials

TODAY = date(2026, 12, 25)
NOTHING = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}


def parse(studies):
    return [trial for trial in map(clinicaltrials.parse_study, studies) if trial]


def test_running_twice_creates_no_duplicates(db, studies):
    run = db.start_run("test", TODAY)
    assert db.save_trials(parse(studies), run) == {"new": 2, "changed": 0, "unchanged": 0}
    assert db.save_trials(parse(studies), run) == {"new": 0, "changed": 0, "unchanged": 2}
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM trials").fetchone()[0] == 2


def test_a_change_updates_the_trial_and_keeps_the_old_version(db, studies):
    run = db.start_run("test", TODAY)
    db.save_trials(parse(studies), run)
    changed = copy.deepcopy(studies)
    changed[0]["protocolSection"]["statusModule"]["overallStatus"] = "COMPLETED"
    assert db.save_trials(parse(changed), run)["changed"] == 1
    with db.connect() as conn:
        status = conn.execute("SELECT status FROM trials WHERE nct_id = 'NCT00000001'").fetchone()[0]
        versions = conn.execute(
            "SELECT count(*) FROM trial_versions WHERE nct_id = 'NCT00000001'"
        ).fetchone()[0]
    assert (status, versions) == ("COMPLETED", 2)


def test_the_start_date_is_stored(db, studies):
    db.save_trials(parse(studies), db.start_run("test", TODAY))
    with db.connect() as conn:
        rows = conn.execute("SELECT start_date, start_date_type FROM trials ORDER BY nct_id")
        assert rows.fetchall() == [(date(2026, 12, 3), "ACTUAL"), (date(2027, 1, 1), "ESTIMATED")]


def test_first_run_looks_back_a_month(db):
    assert db.next_start_date("test", TODAY) == date(2026, 11, 24)


def test_the_data_goes_back_to_the_first_successful_run(db):
    for since, error in ((date(2026, 11, 1), "API was down"), (date(2026, 12, 1), None),
                         (date(2026, 12, 20), None)):
        db.finish_run(db.start_run("test", since), NOTHING, error=error)
    assert db.first_day("test") == date(2026, 12, 1)


def test_a_failed_run_does_not_move_the_start_date(db):
    run = db.start_run("test", TODAY)
    db.finish_run(run, NOTHING, data_date=TODAY, error="API was down")
    assert db.next_start_date("test", TODAY) == date(2026, 11, 24)


def test_the_next_run_starts_from_the_data_date_not_the_run_date(db):
    run = db.start_run("test", TODAY)
    db.finish_run(run, NOTHING, data_date=date(2026, 12, 10))
    assert db.next_start_date("test", TODAY) == date(2026, 12, 8)


def test_a_release_is_stored_once(db):
    run = db.start_run("news", None)
    release = {"url": "https://example.com/a", "company": "Example Pharma", "title": "A title",
               "published": TODAY, "body": "Some text"}
    assert db.save_release(release, run) == 1
    assert db.save_release(release, run) == 0
    assert db.stored_urls("Example Pharma") == {"https://example.com/a"}
    assert db.stored_urls("Another company") == set()
