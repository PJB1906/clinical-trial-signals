"""The daily job: collect trials and press releases, update the search index, score the news and
send the best signals to the CRM.

Run once:            python -m signals.flow
Run every day:       python -m signals.flow --serve
Read old trials again, for example after a new field was added:
                     python -m signals.flow --since 2026-12-17
"""
import argparse
from datetime import date, timedelta
from urllib.parse import urljoin

import requests
from prefect import flow, get_run_logger, task
from prefect.schedules import Cron
from pydantic import ValidationError

from signals import (
    clinicaltrials, config, crm, models, press_releases, scoring, search, store,
)

SOURCE = clinicaltrials.SOURCE
INDEX = "search index"
SCORES = "scores"
CRM = "HubSpot"
TEXTS_AT_ONCE = 50  # saved after each group, so a stopped run does not start from zero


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


@task(retries=3, retry_delay_seconds=[10, 30, 60], retry_condition_fn=worth_retrying)
def download(url: str) -> bytes:
    return press_releases.download(url)


@task
def embed(texts: list[str]) -> list[list[float]]:
    return models.embed(texts)


@flow(name="collect-trials")
def collect_trials(since: date | None = None) -> dict:
    logger = get_run_logger()
    since = since or store.next_start_date(SOURCE, date.today())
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


@flow(name="collect-press-releases", flow_run_name="{site_name}")
def collect_press_releases(site_name: str) -> dict:
    logger = get_run_logger()
    site = press_releases.SITES[site_name]
    run_id = store.start_run(site_name, since=None)
    total = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    try:
        robots_txt = download(urljoin(site.news_page, "/robots.txt"))
        press_releases.check_robots(robots_txt, [site.news_page])
        listed = press_releases.read_news_page(download(site.news_page), site)
        press_releases.check_robots(robots_txt, listed)

        stored = store.stored_urls(site.company)
        new = {url: published for url, published in listed.items() if url not in stored}
        total["unchanged"] = len(listed) - len(new)
        if stored and len(new) == len(listed):
            logger.warning("Every release on the page is new. Older ones may have been missed.")
        for url, published in new.items():
            release = press_releases.read_release(download(url), url, site)
            release.update(url=url, company=site.company, published=published)
            # Saved one by one, so a later failure does not lose the pages already read.
            total["new"] += store.save_release(release, run_id)
    except Exception as error:
        store.finish_run(run_id, total, error=str(error)[:500])
        raise
    store.finish_run(run_id, total)
    logger.info("Done: %s", total)
    return total


@flow(name="update-search-index")
def update_search_index() -> dict:
    """Store the chunks and embeddings of new and changed texts. The others are left alone."""
    logger = get_run_logger()
    run_id = store.start_run(INDEX, since=None)
    total = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    try:
        stored = store.stored_chunks(config.EMBEDDING_MODEL)
        texts = {id: search.chunks(title, conditions, body)
                 for id, title, conditions, body in store.all_texts()}
        waiting = [id for id, chunks in texts.items() if chunks != stored.get(id)]
        total["unchanged"] = len(texts) - len(waiting)
        for start in range(0, len(waiting), TEXTS_AT_ONCE):
            batch = waiting[start : start + TEXTS_AT_ONCE]
            chunks = [chunk for id in batch for chunk in texts[id]]
            vectors = dict(zip(chunks, embed(chunks)))
            for id in batch:
                with_vectors = [(chunk, vectors[chunk]) for chunk in texts[id]]
                store.save_chunks(id, with_vectors, config.EMBEDDING_MODEL)
                total["changed" if id in stored else "new"] += 1
    except Exception as error:
        store.finish_run(run_id, total, error=str(error)[:500])
        raise
    store.finish_run(run_id, total)
    logger.info("Done: %s", total)
    return total


@flow(name="score-signals")
def score_signals() -> dict:
    """Let the model score the news of the last days. Every signal is paid for only once."""
    logger = get_run_logger()
    total = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    if not config.ANTHROPIC_API_KEY:
        logger.warning("Nothing was scored, because there is no ANTHROPIC_API_KEY")
        return total
    run_id = store.start_run(SCORES, since=None)
    today = date.today()
    try:
        for record in store.unscored_signals(today - timedelta(days=config.SCORE_DAYS)):
            try:
                label = scoring.score(record, today)
            except (models.NoAnswer, ValidationError) as error:
                # One bad answer does not stop the others. The next run tries this signal again.
                logger.warning("No score for %s: %s", record.get("url") or record["nct_id"], error)
                total["skipped"] += 1
                continue
            store.save_score(record, label.model_dump(), config.CHAT_MODEL)
            total["new"] += 1
    except Exception as error:
        store.finish_run(run_id, total, error=str(error)[:500])
        raise
    store.finish_run(run_id, total)
    logger.info("Done: %s", total)
    return total


@flow(name="send-to-crm")
def send_to_crm() -> dict:
    """Send the best new signals to HubSpot. Sending them again changes nothing."""
    logger = get_run_logger()
    total = {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    if not config.HUBSPOT_SERVICE_KEY:
        logger.info("Nothing was sent to HubSpot, because there is no HUBSPOT_SERVICE_KEY")
        return total
    run_id = store.start_run(CRM, since=None)
    try:
        total["new"], total["changed"] = crm.send(crm.best_signals(date.today()))
    except Exception as error:
        store.finish_run(run_id, total, error=str(error)[:500])
        raise
    store.finish_run(run_id, total)
    logger.info("Done: %s", total)
    return total


def send_alert(flow, flow_run, state) -> None:
    """Prefect calls this when the daily job has failed."""
    if config.ALERT_WEBHOOK_URL:
        message = f"Daily collection failed: {state.message}"
        requests.post(config.ALERT_WEBHOOK_URL, json={"text": message}, timeout=10)


@flow(name="daily-collection", on_failure=[send_alert])
def collect_all(since: date | None = None) -> None:
    """Every source, one after the other. One that fails does not stop the others."""
    store.create_tables()
    # return_state gives back the outcome of a failed source instead of raising its error here.
    outcomes = {SOURCE: collect_trials(since, return_state=True)}
    for site_name in press_releases.SITES:
        outcomes[site_name] = collect_press_releases(site_name, return_state=True)
    outcomes[INDEX] = update_search_index(return_state=True)
    outcomes[SCORES] = score_signals(return_state=True)
    outcomes[CRM] = send_to_crm(return_state=True)

    problems = [
        f"{source}: {state.result(raise_on_failure=False)}"
        for source, state in outcomes.items() if not state.is_completed()
    ]
    if problems:
        # The job must still end as failed, because that is what sends the alert.
        raise RuntimeError("; ".join(problems))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="keep running, once a day")
    parser.add_argument("--since", type=date.fromisoformat, help="read trials again from this date")
    arguments = parser.parse_args()
    if arguments.serve:
        collect_all.serve(name="daily", schedule=Cron("30 6 * * *", timezone="Asia/Kolkata"))
    else:
        collect_all(arguments.since)
