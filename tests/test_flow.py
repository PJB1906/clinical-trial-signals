import logging
from datetime import date

import pytest
from prefect.states import Completed, Failed

from signals import clinicaltrials, config, flow, press_releases

NEWS = press_releases.SITES["bioarctic.com"].news_page
RESULTS, REPORT = f"{NEWS}2026/made-up-results/", f"{NEWS}2026/made-up-report/"


@pytest.fixture(autouse=True)
def no_prefect_server(monkeypatch):
    """The tests call .fn, the plain function inside a Prefect flow, so no server is needed."""
    monkeypatch.setattr(flow, "get_run_logger", logging.getLogger)


class FakeSite:
    """bioarctic.com with two made-up releases. It remembers which pages were asked for."""

    def __init__(self, saved_page):
        self.asked = []
        self.pages = {
            "https://www.bioarctic.com/robots.txt": b"User-agent: *\nDisallow: /cdn-cgi/",
            NEWS: saved_page("bioarctic_news.html"),
            RESULTS: saved_page("bioarctic_release.html"),
            REPORT: saved_page("bioarctic_release.html"),
        }

    def download(self, url):
        self.asked.append(url)
        return self.pages[url]


@pytest.fixture
def fake_site(saved_page, monkeypatch):
    site = FakeSite(saved_page)
    monkeypatch.setattr(flow, "download", site.download)
    return site


def test_days_the_api_has_not_published_yet_are_not_skipped(db, studies, monkeypatch):
    monkeypatch.setattr(flow, "fetch_data_date", lambda: date(2026, 12, 10))
    monkeypatch.setattr(flow, "fetch_page", lambda since, token: {"studies": studies})
    monkeypatch.setattr(flow, "save_page", flow.save_page.fn)

    flow.collect_trials.fn()
    # The API had nothing after the 10th, so the next run must still cover the 11th.
    assert db.next_start_date(flow.SOURCE, date(2026, 12, 25)) == date(2026, 12, 8)


def test_older_trials_can_be_read_again_from_a_chosen_date(db, studies, monkeypatch):
    asked = []
    monkeypatch.setattr(flow, "fetch_data_date", lambda: date(2026, 12, 10))
    monkeypatch.setattr(flow, "fetch_page", lambda since, token: asked.append(since) or {})
    monkeypatch.setattr(flow, "save_page", flow.save_page.fn)
    flow.collect_trials.fn(since=date(2026, 11, 1))
    assert asked == [date(2026, 11, 1)]


def test_a_second_run_adds_and_downloads_nothing_again(db, fake_site):
    first = flow.collect_press_releases.fn("bioarctic.com")
    assert first == {"new": 2, "changed": 0, "unchanged": 0, "skipped": 0}

    fake_site.asked.clear()
    second = flow.collect_press_releases.fn("bioarctic.com")
    assert second == {"new": 0, "changed": 0, "unchanged": 2, "skipped": 0}
    assert fake_site.asked == ["https://www.bioarctic.com/robots.txt", NEWS]


def test_a_failure_halfway_keeps_what_was_already_read(db, fake_site):
    good_page = fake_site.pages[REPORT]
    fake_site.pages[REPORT] = b"<html></html>"
    with pytest.raises(press_releases.LayoutChanged, match=REPORT):
        flow.collect_press_releases.fn("bioarctic.com")
    assert db.stored_urls("BioArctic AB") == {RESULTS}

    fake_site.pages[REPORT] = good_page
    total = flow.collect_press_releases.fn("bioarctic.com")
    assert (total["new"], total["unchanged"]) == (1, 1)


@pytest.mark.parametrize("closed, may_open", [("/", []), ("/media/press-releases/2026/", [NEWS])])
def test_a_page_closed_by_robots_txt_is_never_opened(db, fake_site, closed, may_open):
    robots = "https://www.bioarctic.com/robots.txt"
    fake_site.pages[robots] = f"User-agent: *\nDisallow: {closed}".encode()
    with pytest.raises(press_releases.NotAllowed):
        flow.collect_press_releases.fn("bioarctic.com")
    assert fake_site.asked == [robots, *may_open]


def test_a_possible_gap_is_a_warning_but_the_first_run_is_not(db, fake_site, caplog):
    flow.collect_press_releases.fn("bioarctic.com")
    assert "may have been missed" not in caplog.text

    # Two other releases have replaced the ones we know, as after a long break.
    new_page = fake_site.pages[NEWS].replace(b"made-up-results", b"a").replace(b"made-up-report", b"b")
    release = fake_site.pages[RESULTS]
    fake_site.pages.update({NEWS: new_page, f"{NEWS}2026/a/": release, f"{NEWS}2026/b/": release})
    flow.collect_press_releases.fn("bioarctic.com")
    assert "may have been missed" in caplog.text


def test_a_layout_change_is_recorded_as_a_failed_run(db, fake_site, monkeypatch):
    monkeypatch.setattr(press_releases, "SITES", {
        "bioarctic.com": press_releases.Site("BioArctic AB", NEWS, ".gone", "span", "%Y", ("p",)),
    })
    with pytest.raises(press_releases.LayoutChanged):
        flow.collect_press_releases.fn("bioarctic.com")
    with db.connect() as conn:
        status, error = conn.execute("SELECT status, error FROM runs").fetchone()
        assert conn.execute("SELECT count(*) FROM press_releases").fetchone()[0] == 0
    assert status == "failed" and error.startswith("Found no releases (.gone)")


def test_one_broken_source_does_not_stop_the_others(db, monkeypatch):
    ran = []

    def fake_news(site_name, return_state):
        ran.append(site_name)
        if site_name == "orionpharma.com":
            return Failed(data=press_releases.LayoutChanged("Found no releases"))
        return Completed()

    monkeypatch.setattr(flow, "collect_trials", lambda since, return_state: Completed())
    monkeypatch.setattr(flow, "collect_press_releases", fake_news)
    monkeypatch.setattr(flow, "update_search_index", lambda return_state: Completed())
    with pytest.raises(RuntimeError, match="^orionpharma.com: Found no releases$"):
        flow.collect_all.fn()
    assert ran == ["orionpharma.com", "bioarctic.com"]


def test_only_new_and_changed_texts_are_embedded(db, studies, monkeypatch):
    embedded = []

    def fake_embed(texts):
        embedded.extend(texts)
        return [[1.0, 0.0]] * len(texts)

    monkeypatch.setattr(flow, "embed", fake_embed)
    trials = [clinicaltrials.parse_study(study) for study in studies[:2]]
    db.save_trials(trials, db.start_run("test", date(2026, 12, 25)))

    assert flow.update_search_index.fn()["new"] == 2
    embedded.clear()
    assert flow.update_search_index.fn()["unchanged"] == 2 and embedded == []

    trials[0].update(summary="A new summary.", content_hash="another")
    db.save_trials(trials, db.start_run("test", date(2026, 12, 25)))
    total = flow.update_search_index.fn()
    assert (total["changed"], total["unchanged"]) == (1, 1)
    assert embedded == ["Conditions: Asthma",
                        f"{trials[0]['title']}\nConditions: Asthma\nA new summary."]
    assert db.stored_chunks(config.EMBEDDING_MODEL)["NCT00000001"] == embedded


def test_another_embedding_model_means_a_new_index(db, studies, monkeypatch):
    monkeypatch.setattr(flow, "embed", lambda texts: [[1.0, 0.0]] * len(texts))
    run = db.start_run("test", date(2026, 12, 25))
    db.save_trials([clinicaltrials.parse_study(studies[0])], run)
    flow.update_search_index.fn()
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "another/model")
    assert flow.update_search_index.fn()["new"] == 1
    with db.connect() as conn:
        assert conn.execute("SELECT DISTINCT model FROM chunks").fetchall() == [("another/model",)]
