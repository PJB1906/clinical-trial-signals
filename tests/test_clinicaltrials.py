from datetime import date

import requests

from signals import clinicaltrials, flow


def test_reads_the_fields_we_store(studies):
    trial = clinicaltrials.parse_study(studies[0])
    assert trial["nct_id"] == "NCT00000001"
    assert trial["sponsor"] == "Example Pharma"
    assert trial["phases"] == ["PHASE3"]
    assert trial["last_updated"] == date(2026, 12, 20)


def test_a_real_start_and_a_planned_start_are_told_apart(studies):
    started, planned = (clinicaltrials.parse_study(study) for study in studies[:2])
    assert (started["start_date"], started["start_date_type"]) == (date(2026, 12, 3), "ACTUAL")
    # The API gives only a month for many planned starts.
    assert (planned["start_date"], planned["start_date_type"]) == (date(2027, 1, 1), "ESTIMATED")


def test_missing_optional_fields_do_not_crash(studies):
    trial = clinicaltrials.parse_study(studies[1])
    assert trial["phases"] == [] and trial["summary"] is None and trial["first_posted"] is None


def test_a_study_without_a_title_is_skipped(studies):
    assert clinicaltrials.parse_study(studies[2]) is None


def test_year_and_month_only_dates():
    assert clinicaltrials.to_date("2026-12") == date(2026, 12, 1)


def test_request_asks_for_changes_since_the_date(monkeypatch):
    seen = {}

    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"studies": []}

    def fake_get(url, params, timeout):
        seen.update(params)
        return Reply()

    monkeypatch.setattr(requests, "get", fake_get)
    clinicaltrials.fetch_page(date(2026, 12, 20), "abc")
    assert "RANGE[2026-12-20,MAX]" in seen["filter.advanced"]
    assert seen["pageToken"] == "abc"


def test_data_date_is_the_day_the_api_was_refreshed(monkeypatch):
    # The API's real reply on 24 December 2026: its data was two days old.
    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"apiVersion": "2.0.5", "dataTimestamp": "2026-12-22T10:00:05"}

    monkeypatch.setattr(requests, "get", lambda url, timeout: Reply())
    assert clinicaltrials.fetch_data_date() == date(2026, 12, 22)


def test_only_temporary_errors_are_retried():
    class State:
        def __init__(self, error): self.error = error
        def result(self, raise_on_failure): return self.error

    def http_error(code):
        response = requests.Response()
        response.status_code = code
        return State(requests.HTTPError(response=response))

    assert flow.worth_retrying(None, None, http_error(503))
    assert flow.worth_retrying(None, None, http_error(429))
    assert flow.worth_retrying(None, None, State(requests.Timeout()))
    assert not flow.worth_retrying(None, None, http_error(400))
