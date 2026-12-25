import json
import logging
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from signals import clinicaltrials, config, crm, flow

TODAY = date.today()


@pytest.fixture
def hubspot(monkeypatch):
    """A small stand-in for HubSpot that keeps companies by their unique key, as HubSpot does."""
    class Server(BaseHTTPRequestHandler):
        fields, companies, failures = [{"name": "name"}], {}, []

        def answer(self, status, body):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self.answer(200, {"results": Server.fields})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.headers["Authorization"] != "Bearer a-key":
                return self.answer(401, {"message": "wrong key"})
            if Server.failures:
                return self.answer(Server.failures.pop(0), {"message": "try later"})
            if "properties/2026" in self.path:
                Server.fields.append(body)
                return self.answer(201, body)
            results = []
            for item in body["inputs"]:
                unique = [f["name"] for f in Server.fields if f.get("hasUniqueValue")]
                assert item["idProperty"] in unique and len(body["inputs"]) <= 100
                results.append({"new": item["id"] not in Server.companies})
                Server.companies.setdefault(item["id"], {}).update(item["properties"])
            self.answer(200, {"results": results})

        def log_message(self, *arguments):
            pass

    server = HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(crm, "HUBSPOT_URL", url)
    monkeypatch.setattr(crm.RETRY, "backoff_factor", 0)
    monkeypatch.setattr(config, "HUBSPOT_SERVICE_KEY", "a-key")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield Server
    server.shutdown()


def signal(company="Pfizer", **values):
    return {"company": company, "signal": "NCT00000001", "urgency": 5, "reason": "Why",
            "scored_on": TODAY, **values}


def test_sending_twice_makes_no_duplicates(hubspot):
    assert crm.send([signal(), signal("Roche")]) == (2, 0)
    hubspot.companies["pfizer"]["phone"] = "typed by a salesperson"
    assert crm.send([signal("PFIZER", urgency=4), signal("Roche")]) == (0, 2)
    assert len(hubspot.companies) == 2 and len(hubspot.fields) == 1 + len(crm.FIELDS)
    pfizer = hubspot.companies["pfizer"]
    assert (pfizer["signal_urgency"], pfizer["phone"]) == ("4", "typed by a salesperson")
    assert pfizer["signal_link"] == "https://clinicaltrials.gov/study/NCT00000001"


def test_many_companies_are_sent_in_parts(hubspot):
    assert crm.send([signal(f"Company {number}") for number in range(150)]) == (150, 0)


def test_nothing_to_send_is_not_an_error(hubspot):
    assert crm.send([]) == (0, 0) and len(hubspot.fields) == 1


def test_a_short_problem_is_tried_again(hubspot):
    hubspot.failures += [429, 503]
    assert crm.send([signal()]) == (1, 0)


@pytest.mark.parametrize("status", [400, 207])
def test_a_refused_or_half_saved_request_is_an_error(hubspot, status):
    crm.create_missing_fields()
    hubspot.failures.append(status)
    with pytest.raises(requests.HTTPError, match=f"{status}.*try later"):
        crm.send([signal()])


def test_a_wrong_or_missing_key_is_an_error(hubspot, monkeypatch):
    monkeypatch.setattr(config, "HUBSPOT_SERVICE_KEY", "another")
    with pytest.raises(requests.HTTPError, match="wrong key"):
        crm.send([signal()])
    monkeypatch.setattr(config, "HUBSPOT_SERVICE_KEY", "")
    with pytest.raises(ValueError, match="HUBSPOT_SERVICE_KEY"):
        crm.send([signal()])


@pytest.fixture
def scored(db, studies):
    """Four trials of the companies A (twice, also in capitals), B and C."""
    def save(number, company, **label):
        trial = clinicaltrials.parse_study(studies[0])
        trial.update(nct_id=f"NCT{number}", sponsor=company, content_hash=str(number))
        db.save_trials([trial], db.start_run("test", None))
        label = {"type": "planned", "relevance": "high", "urgency": 5, "reason": "Why", **label}
        db.save_score(trial, label, "model")
    save(1, "A", urgency=4)
    save(2, "a", urgency=5)
    save(3, "B", urgency=4)
    save(4, "C", relevance="low")
    save(5, "D", urgency=3)
    return db


def test_only_the_best_signal_of_each_company_is_sent(scored):
    best = scored.top_signals(TODAY - timedelta(days=7), 10)
    assert [(row["company"], row["signal"]) for row in best] == [("a", "NCT2"), ("B", "NCT3")]
    assert len(scored.top_signals(TODAY - timedelta(days=7), 1)) == 1
    assert scored.top_signals(TODAY + timedelta(days=2), 10) == []


def test_the_daily_job_sends_and_records_it(scored, hubspot, monkeypatch):
    monkeypatch.setattr(flow, "get_run_logger", logging.getLogger)
    assert flow.send_to_crm.fn()["new"] == 2
    assert flow.send_to_crm.fn()["changed"] == 2
    monkeypatch.setattr(config, "HUBSPOT_SERVICE_KEY", "")
    assert flow.send_to_crm.fn() == {"new": 0, "changed": 0, "unchanged": 0, "skipped": 0}
    with scored.connect() as conn:
        runs = conn.execute("SELECT status, new_count, changed_count FROM runs "
                            "WHERE source = 'HubSpot' ORDER BY id").fetchall()
    assert runs == [("success", 2, 0), ("success", 0, 2)]
