"""Settings, read from environment variables (or a local .env file)."""
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://signals:signals@localhost:5432/signals")
ALERT_WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "")

CTGOV_URL = os.getenv("CTGOV_URL", "https://clinicaltrials.gov/api/v2/studies")
CTGOV_VERSION_URL = os.getenv("CTGOV_VERSION_URL", "https://clinicaltrials.gov/api/v2/version")
# Company-sponsored trials of a treatment: the kind of organisation that buys trial software.
CTGOV_FILTER = os.getenv(
    "CTGOV_FILTER", "AREA[LeadSponsorClass]INDUSTRY AND AREA[StudyType]INTERVENTIONAL"
)
PAGE_SIZE = int(os.getenv("PAGE_SIZE", "100"))
MAX_PAGES = int(os.getenv("MAX_PAGES", "100"))  # stops a bug from looping forever

# A month, so that "Which trials started this month?" gets a complete answer: a trial that has
# started was always updated after its start.
FIRST_RUN_DAYS = int(os.getenv("FIRST_RUN_DAYS", "31"))
# Each run looks back a little further than the last one, so late updates are not missed.
OVERLAP_DAYS = int(os.getenv("OVERLAP_DAYS", "2"))

# Press releases. The wait can be made longer but never shorter than we promise in docs/SOURCES.md.
SCRAPE_WAIT = max(2.0, float(os.getenv("SCRAPE_WAIT", "2")))
# An honest name for the scraper. Add a contact if site owners should be able to reach you.
USER_AGENT = os.getenv("SCRAPER_USER_AGENT") or "press-release-collector/1.0"

# The AI models. The search model runs on this computer, so it is free and has no daily limit.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL") or "BAAI/bge-small-en-v1.5"
CHAT_MODEL = os.getenv("CHAT_MODEL") or "claude-haiku-5-5"
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# Only news from the last days is scored, so the first run does not pay for thousands of old trials.
SCORE_DAYS = int(os.getenv("SCORE_DAYS", "7"))

# The CRM of the sales team. Without a key nothing is sent.
HUBSPOT_SERVICE_KEY = os.getenv("HUBSPOT_SERVICE_KEY", "")
# How many companies at most are sent in one day. A long list helps nobody.
CRM_COMPANIES = int(os.getenv("CRM_COMPANIES", "20"))
