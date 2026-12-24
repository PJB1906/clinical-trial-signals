import logging
from datetime import date

from signals import flow


def test_days_the_api_has_not_published_yet_are_not_skipped(db, studies, monkeypatch):
    # .fn is the plain function inside a Prefect flow or task, so no Prefect server is needed.
    monkeypatch.setattr(flow, "get_run_logger", logging.getLogger)
    monkeypatch.setattr(flow, "fetch_data_date", lambda: date(2026, 12, 10))
    monkeypatch.setattr(flow, "fetch_page", lambda since, token: {"studies": studies})
    monkeypatch.setattr(flow, "save_page", flow.save_page.fn)

    flow.collect_trials.fn()
    # The API had nothing after the 10th, so the next run must still cover the 11th.
    assert db.next_start_date(flow.SOURCE, date(2026, 12, 25)) == date(2026, 12, 8)
