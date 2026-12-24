from datetime import date

import pytest
import requests

from signals import config, press_releases
from signals.press_releases import SITES, LayoutChanged, NotAllowed

ORION, BIOARCTIC = SITES["orionpharma.com"], SITES["bioarctic.com"]


def test_news_pages_give_every_release_with_its_date(saved_page):
    folder = "https://www.orionpharma.com/newsroom/all-news/releases"
    assert press_releases.read_news_page(saved_page("orion_news.html"), ORION) == {
        f"{folder}/press-releases/2026/made-up-trial/": date(2026, 12, 21),
        f"{folder}/stock-releases/2026/made-up-shares/": date(2026, 9, 4),
    }
    folder = "https://www.bioarctic.com/media/press-releases/2026"
    assert press_releases.read_news_page(saved_page("bioarctic_news.html"), BIOARCTIC) == {
        f"{folder}/made-up-results/": date(2026, 12, 8),
        f"{folder}/made-up-report/": date(2026, 11, 25),
    }


def test_a_release_keeps_its_paragraphs_and_table_cells_apart(saved_page):
    release = press_releases.read_release(saved_page("orion_release.html"), "url", ORION)
    assert release["title"] == "Example Pharma starts a made-up Phase 3 trial"
    assert release["body"].split("\n") == [
        "EXAMPLE PHARMA", "PRESS RELEASE", "21 DECEMBER 2026 at 15.00 EET",
        "Example City, December 21, 2026 – This text was invented for a test. "
        "It describes no real trial.",
        "Shares bought", "1,200", "Shares held", "3,400",
    ]


def test_invisible_characters_are_removed(saved_page):
    release = press_releases.read_release(saved_page("bioarctic_release.html"), "url", BIOARCTIC)
    assert release["title"] == "Made-up results presented by Example Biotech"
    assert release["body"].split("\n") == [
        "Example Town, December 8, 2026 – An invented introduction.",
        "The first made-up paragraph.", "The second made-up paragraph.",
    ]


def test_a_news_page_with_a_new_layout_is_an_error(saved_page):
    page = saved_page("bioarctic_news.html").replace(b"press-release-listing", b"new-design")
    with pytest.raises(LayoutChanged, match="Found no releases"):
        press_releases.read_news_page(page, BIOARCTIC)


def test_a_link_to_another_website_is_not_followed(saved_page):
    page = saved_page("bioarctic_news.html").replace(
        b'href="/media/press-releases/2026/made-up-report/"',
        b'href="https://example.com/media/press-releases/2026/made-up-report/"',
    )
    releases = press_releases.read_news_page(page, BIOARCTIC)
    assert list(releases) == ["https://www.bioarctic.com/media/press-releases/2026/made-up-results/"]


def test_a_new_date_format_is_an_error(saved_page):
    page = saved_page("orion_news.html").replace(b"12/21/2026", b"21.12.2026")
    with pytest.raises(LayoutChanged, match="found '21.12.2026'"):
        press_releases.read_news_page(page, ORION)


@pytest.mark.parametrize("part", ["h1", "__intro", "__bodytext"])
def test_a_release_without_one_of_its_parts_is_an_error(saved_page, part):
    page = saved_page("bioarctic_release.html").replace(part.encode(), b"renamed")
    with pytest.raises(LayoutChanged, match=f"{part} on https://example.com/a"):
        press_releases.read_release(page, "https://example.com/a", BIOARCTIC)


def test_robots_txt_is_obeyed():
    rules = b"User-agent: *\nDisallow: /private/"
    press_releases.check_robots(rules, ["https://example.com/news/"])
    with pytest.raises(NotAllowed, match="/private/a"):
        press_releases.check_robots(rules, ["https://example.com/news/", "https://example.com/private/a"])


def test_a_download_waits_first_and_says_who_we_are(monkeypatch):
    waits, sent = [], {}

    class Reply:
        content = b"page"
        def raise_for_status(self): pass

    def fake_get(url, headers, timeout):
        sent.update(headers)
        return Reply()

    monkeypatch.setattr(press_releases.time, "sleep", waits.append)
    monkeypatch.setattr(requests, "get", fake_get)
    assert press_releases.download("https://example.com/") == b"page"
    assert waits == [config.SCRAPE_WAIT] and config.SCRAPE_WAIT >= 2
    assert sent == {"User-Agent": config.USER_AGENT}
