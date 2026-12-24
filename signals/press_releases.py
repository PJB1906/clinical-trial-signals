"""Read press releases from company news pages. What each site allows is in docs/SOURCES.md."""
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup, Tag

from signals import config


@dataclass(frozen=True)
class Site:
    """Where to look on one company's website, written as CSS selectors."""
    company: str  # spelled as on ClinicalTrials.gov, so releases and trials can be joined
    news_page: str
    link: str  # one link per release on the news page
    link_date: str  # the date, inside that link
    date_format: str
    text: tuple[str, ...]  # the parts of a release page that hold the text


# The links must start with the site's own path. A link to another site is not followed, because we
# have not checked the rules of that site.
SITES = {
    "orionpharma.com": Site(
        company="Orion Corporation, Orion Pharma",
        news_page="https://www.orionpharma.com/newsroom/all-news/?type=Releases",
        link="main a[href^='/newsroom/all-news/releases/']",
        link_date="div",
        date_format="%m/%d/%Y",
        text=(".text-content--release",),
    ),
    "bioarctic.com": Site(
        company="BioArctic AB",
        news_page="https://www.bioarctic.com/media/press-releases/",
        link=".press-release-listing a[href^='/media/press-releases/']",
        link_date="._details span",
        date_format="%b %d, %Y",
        text=(".__intro", ".__bodytext"),
    ),
}


class LayoutChanged(Exception):
    """A page does not look the way SITES describes. An error is better than empty data."""


class NotAllowed(Exception):
    """The site's robots.txt does not allow us to read a page."""


def download(url: str) -> bytes:
    """Get one page. The wait and the honest name are promises made in docs/SOURCES.md."""
    time.sleep(config.SCRAPE_WAIT)
    response = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=30)
    response.raise_for_status()
    return response.content


def check_robots(robots_txt: bytes, urls: Iterable[str]) -> None:
    """Stop if the site does not allow one of these pages. Its rules can change at any time."""
    rules = RobotFileParser()
    rules.parse(robots_txt.decode("utf-8", "replace").splitlines())
    for url in urls:
        if not rules.can_fetch(config.USER_AGENT, url):
            raise NotAllowed(f"robots.txt does not allow {url}")


def read_news_page(page: bytes, site: Site) -> dict[str, date]:
    """The address and date of every release on the news page, newest first."""
    links = BeautifulSoup(page, "html.parser").select(site.link)
    if not links:
        raise LayoutChanged(f"Found no releases ({site.link}) on {site.news_page}")
    return {urljoin(site.news_page, link["href"]): read_date(link, site) for link in links}


def read_date(link: Tag, site: Site) -> date:
    tag = link.select_one(site.link_date)
    words = tag.get_text().split() if tag else []
    # More text can follow the date, such as the time. Keep only as many words as the format has.
    text = " ".join(words[: len(site.date_format.split())])
    try:
        return datetime.strptime(text, site.date_format).date()
    except ValueError:
        raise LayoutChanged(f"Expected a date like {site.date_format}, found '{text}'") from None


def read_release(page: bytes, url: str, site: Site) -> dict:
    """The title and text of one release. Every part must be there, or it is an error."""
    soup = BeautifulSoup(page, "html.parser")
    parts = []
    for selector in ("h1", *site.text):
        text = readable(soup.select_one(selector))
        if not text:
            raise LayoutChanged(f"Found no text in {selector} on {url}")
        parts.append(text)
    return {"title": parts[0], "body": "\n".join(parts[1:])}


def readable(tag: Tag | None) -> str:
    """The text of one part of a page, with one paragraph per line."""
    if tag is None:
        return ""
    # A line break in the HTML source means nothing, so mark the real ends of lines ourselves.
    for end in tag.find_all(["p", "br", "li", "td", "th", "h2", "h3", "h4"]):
        end.append("¶")
    # Some sites hide characters inside words, so a search for "presented" would find nothing.
    text = tag.get_text().replace("\u00ad", "").replace("\u200b", "")
    lines = [" ".join(line.split()) for line in text.split("¶")]
    return "\n".join(line for line in lines if line)
