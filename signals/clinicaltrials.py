"""Read trials from the ClinicalTrials.gov API (version 2)."""
import hashlib
import json
from datetime import date, datetime

import requests

from signals import config

SOURCE = "clinicaltrials.gov"

# Ask only for the fields we store. This keeps responses small.
FIELDS = ",".join([
    "NCTId", "BriefTitle", "LeadSponsorName", "LeadSponsorClass", "OverallStatus", "Phase",
    "Condition", "BriefSummary", "StartDate", "StartDateType", "StudyFirstPostDate",
    "LastUpdatePostDate",
])


def fetch_page(since: date, page_token: str | None = None) -> dict:
    """Get one page of trials updated on or after `since`."""
    updated = f"AREA[LastUpdatePostDate]RANGE[{since.isoformat()},MAX]"
    params = {
        "format": "json",
        "fields": FIELDS,
        "pageSize": config.PAGE_SIZE,
        "filter.advanced": f"{config.CTGOV_FILTER} AND {updated}",
    }
    if page_token:
        params["pageToken"] = page_token
    response = requests.get(config.CTGOV_URL, params=params, timeout=30)
    response.raise_for_status()  # turns a 4xx or 5xx reply into an error
    return response.json()


def fetch_data_date() -> date:
    """The day the API last refreshed its data. It can be days behind today."""
    response = requests.get(config.CTGOV_VERSION_URL, timeout=30)
    response.raise_for_status()
    return datetime.fromisoformat(response.json()["dataTimestamp"]).date()


def parse_study(study: dict) -> dict | None:
    """Turn the API's nested JSON into one flat record. Returns None if it is unusable."""
    protocol = study.get("protocolSection", {})
    identity = protocol.get("identificationModule", {})
    status = protocol.get("statusModule", {})
    sponsor = protocol.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})

    nct_id, title = identity.get("nctId"), identity.get("briefTitle")
    if not nct_id or not title:
        return None

    return {
        "nct_id": nct_id,
        "title": title,
        "sponsor": sponsor.get("name"),
        "sponsor_class": sponsor.get("class"),
        "status": status.get("overallStatus"),
        "phases": protocol.get("designModule", {}).get("phases", []),
        "conditions": protocol.get("conditionsModule", {}).get("conditions", []),
        "summary": protocol.get("descriptionModule", {}).get("briefSummary"),
        "start_date": to_date(status.get("startDateStruct", {}).get("date")),
        "start_date_type": status.get("startDateStruct", {}).get("type"),
        "first_posted": to_date(status.get("studyFirstPostDateStruct", {}).get("date")),
        "last_updated": to_date(status.get("lastUpdatePostDateStruct", {}).get("date")),
        "content_hash": content_hash(study),
        "raw": study,
    }


def to_date(value: str | None) -> date | None:
    """The API sends full dates, but sometimes only a year and month. Those become the 1st."""
    if not value:
        return None
    return date.fromisoformat(value if len(value) == 10 else f"{value}-01")


def content_hash(study: dict) -> str:
    """A fingerprint of the trial. If any field changes, the fingerprint changes."""
    text = json.dumps(study, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()
