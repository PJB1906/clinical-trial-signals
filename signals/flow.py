"""The daily job: collect new and changed trials, with retries and a failure alert.

Run once:            python -m signals.flow
Run every day:       python -m signals.flow --serve
"""
import argparse
from datetime import date

import requests
from prefect import flow, get_run_logger, task
from prefect.schedules import Cron

from signals import clinicaltrials, config, store

SOURCE = "clinicaltrials.gov"


def worth_retrying(task, task_run, state) -> bool:
    """Retry timeouts, rate limits (429) and server errors. A bad request will not fix itself."""
    error = state.result(raise_on_failure=False)
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return error.response.status_code == 429 or error.response.status_code >= 500
    return isinstance(error, requests.RequestException)


@task(retries=3, retry_delay_seconds=[10, 30, 60], retry_condition_fn=worth_retrying)
def fetch_data_date() -> date:
    return clinicaltrials.fetch_data_date()


@task(retries=3, retry_delay_seconds=[10, 30, 60], retry_condition_fn=worth_retrying)
def fetch_page(since: date, page_token: str | None) -> dict:
    return clinicaltrials.fetch_page(since, page_token)


@task(retries=2, retry_delay_seconds=5)
def save_page(studies: list[dict], run_id: int) -> dict:
    trials = [clinicaltrials.parse_study(study) for study in studies]
    usable = [trial for trial in trials if trial]
    counts = store.save_trials(usable, run_id)
    return {**counts, "skipped": len(trials) - len(usable)}


def send_alert(flow, flow_run, state) -> None:
    """Prefect calls this when the whole job has failed."""
    if config.ALERT_WEBHOOK_URL:
        message = f"Trial collection failed: {state.message}"
        requests.post(config.ALERT_WEBHOOK_URL, json={"text": message}, timeout=10)


@flow(name="collect-trials", on_failure=[send_alert])
def collect_trials() -> dict:
    logger = get_run_logger()
    store.create_tables()
    since = store.next_start_date(SOURCE, date.today())
    run_id = store.start_run(SOURCE, since)
    logger.info("Collecting trials updated since %s", since)

    total = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    try:
        # Asked before the first page. If the API refreshes while we are collecting, the older
        # date is the safe one: the next run reads the new data again.
        data_date = fetch_data_date()
        logger.info("The API last refreshed its data on %s", data_date)
        token = None
        for _ in range(config.MAX_PAGES):
            page = fetch_page(since, token)
            for name, count in save_page(page.get("studies", []), run_id).items():
                total[name] += count
            token = page.get("nextPageToken")  # missing on the last page
            if not token:
                break
        else:
            raise RuntimeError(f"Stopped after {config.MAX_PAGES} pages; raise MAX_PAGES if needed")
    except Exception as error:
        # A failed run is recorded but not used as a starting point, so the next one covers it.
        store.finish_run(run_id, total, error=str(error)[:500])
        raise
    store.finish_run(run_id, total, data_date=data_date)
    logger.info("Done: %s", total)
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="keep running, once a day")
    if parser.parse_args().serve:
        collect_trials.serve(name="daily", schedule=Cron("30 6 * * *", timezone="Asia/Kolkata"))
    else:
        collect_trials()
