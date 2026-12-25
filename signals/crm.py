"""Send the best signals to HubSpot, one company record for each company.

    python -m signals.crm          show what would be sent
    python -m signals.crm send     send it

HubSpot itself prevents duplicates. Each company has a key that must be unique there, and we ask
HubSpot to "create or update" by this key. So sending twice gives the same records.
"""
import sys
from datetime import date, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from signals import config, store

HUBSPOT_URL = "https://api.hubapi.com"
KEY = "signal_company_key"
AT_ONCE = 100  # HubSpot takes at most 100 records in one request

# Our own fields. We write only these and the name of the company, so what a salesperson has typed
# into other fields stays.
FIELDS = [
    {"name": KEY, "label": "Signal: company key", "type": "string", "fieldType": "text",
     "hasUniqueValue": True},
    {"name": "signal_urgency", "label": "Signal: urgency (5 = call this week)", "type": "number",
     "fieldType": "number"},
    {"name": "signal_reason", "label": "Signal: why call", "type": "string",
     "fieldType": "textarea"},
    {"name": "signal_link", "label": "Signal: source", "type": "string", "fieldType": "text"},
    {"name": "signal_date", "label": "Signal: scored on", "type": "date", "fieldType": "date"},
]

# Waits 2, 4 and 8 seconds after a rate limit or a server error. Trying again is safe, because the
# same request always leads to the same records.
RETRY = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504],
              allowed_methods=["GET", "POST"], raise_on_status=False)


def call(method: str, path: str, body: dict | None = None) -> dict:
    if not config.HUBSPOT_SERVICE_KEY:
        raise ValueError("There is no HUBSPOT_SERVICE_KEY in the .env file")
    with requests.Session() as session:
        session.mount(HUBSPOT_URL, HTTPAdapter(max_retries=RETRY))
        response = session.request(
            method, f"{HUBSPOT_URL}{path}", json=body, timeout=30,
            headers={"Authorization": f"Bearer {config.HUBSPOT_SERVICE_KEY}"})
    # 207 means that only a part of the records was saved.
    if not response.ok or response.status_code == 207:
        raise requests.HTTPError(f"HubSpot: {response.status_code} {response.text[:300]}",
                                 response=response)
    return response.json()


def create_missing_fields() -> None:
    reply = call("GET", "/crm/properties/2026-09/companies")
    existing = {field["name"] for field in reply["results"]}
    for field in FIELDS:
        if field["name"] not in existing:
            call("POST", "/crm/properties/2026-09/companies",
                 {**field, "groupName": "companyinformation"})


def best_signals(today: date) -> list[dict]:
    return store.top_signals(today - timedelta(days=config.SCORE_DAYS), config.CRM_COMPANIES)


def link(signal: str) -> str:
    return signal if signal.startswith("http") else f"https://clinicaltrials.gov/study/{signal}"


def as_company(signal: dict) -> dict:
    # Small letters, so that "PFIZER" and "Pfizer" are the same company.
    key = signal["company"].lower()
    return {"idProperty": KEY, "id": key, "properties": {
        KEY: key, "name": signal["company"], "signal_urgency": str(signal["urgency"]),
        "signal_reason": signal["reason"], "signal_link": link(signal["signal"]),
        "signal_date": signal["scored_on"].isoformat()}}


def send(signals: list[dict]) -> tuple[int, int]:
    """Create or update the companies. Returns how many were created and how many updated."""
    if not signals:
        return 0, 0
    create_missing_fields()
    companies = [as_company(signal) for signal in signals]
    results = []
    for start in range(0, len(companies), AT_ONCE):
        reply = call("POST", "/crm/objects/2026-09/companies/batch/upsert",
                     {"inputs": companies[start : start + AT_ONCE]})
        results += reply["results"]
    created = sum(result["new"] for result in results)
    return created, len(results) - created


def main() -> None:
    signals = best_signals(date.today())
    for signal in signals:
        print(f"{signal['urgency']}  {signal['company']}\n   {signal['reason']}\n"
              f"   {link(signal['signal'])}")
    print(f"\n{len(signals)} companies.")
    if "send" in sys.argv:
        print("HubSpot: {} created, {} updated.".format(*send(signals)))
    else:
        print("Nothing was sent. To send them: python -m signals.crm send")


if __name__ == "__main__":
    try:
        main()
    except (requests.RequestException, ValueError) as error:
        sys.exit(str(error))  # for example: a missing key, or a key without the right scopes
