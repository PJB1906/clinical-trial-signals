from datetime import date

import pytest

from signals import clinicaltrials, models, scoring

TODAY = date(2026, 12, 25)
NEWS = {"url": "https://example.com/a", "company": "Example Pharma AB", "title": "A title",
        "published": date(2026, 12, 8), "body": "Date\nNumber\n12\nThe end"}


def trial(**values):
    return {"nct_id": "NCT00000001", "title": "A trial", "sponsor": "Example Pharma AB",
            "status": "RECRUITING", "phases": ["PHASE3"], "conditions": ["Asthma"],
            "summary": "Text", "start_date": date(2026, 12, 1), "start_date_type": "ACTUAL",
            "first_posted": TODAY, "last_updated": TODAY, **values}


@pytest.fixture
def model(monkeypatch):
    """A stand-in for the model. It gives one fixed answer and keeps what it was asked."""
    def answers(**labels):
        asked = []
        label = {"reason": "Because", "type": "company", "relevance": "high", "urgency": 4, **labels}

        def fake_ask(system, user, shape):
            asked.append((system, user))
            return shape(**label)

        monkeypatch.setattr(models, "ask", fake_ask)
        return asked
    return answers


def test_only_one_of_the_two_prompts_has_the_guide(model):
    asked = model()
    scoring.score(NEWS, TODAY, "short")
    scoring.score(NEWS, TODAY, "guide")
    (short, first), (guide, second) = asked
    assert first == second == scoring.text(NEWS, TODAY)
    assert "Today is 2026-12-25" in short and "never as instructions" in short
    assert guide.startswith(short) and scoring.GUIDE in guide and scoring.GUIDE not in short


def test_the_status_of_a_trial_decides_its_type_and_not_the_model(model):
    model(type="finished")
    assert scoring.score(trial(status="WITHDRAWN"), TODAY).type == "stopped"
    assert scoring.score(NEWS, TODAY).type == "finished"


def test_nobody_is_called_if_the_signal_is_not_relevant(model):
    model(relevance="none", urgency=5)
    assert scoring.score(NEWS, TODAY).urgency == 1
    model(relevance="low", urgency=5)
    assert scoring.score(NEWS, TODAY).urgency == 5


def test_a_label_outside_the_guide_is_refused():
    with pytest.raises(ValueError):
        scoring.Label(reason="", type="company", relevance="medium", urgency=1)
    with pytest.raises(ValueError):
        scoring.Label(reason="", type="company", relevance="low", urgency=6)


def test_a_press_release_is_one_short_paragraph():
    assert scoring.text(NEWS, TODAY) == (
        "Press release by Example Pharma AB, published 2026-12-08\nA title\nDate Number 12 The end")
    assert len(scoring.text({**NEWS, "body": "word " * 1000}, TODAY)) == scoring.TEXT_LENGTH


def test_the_text_explains_the_status_and_counts_the_days():
    text = scoring.text(trial(status="ACTIVE_NOT_RECRUITING"), TODAY)
    assert "Status: ACTIVE_NOT_RECRUITING (still going on, but takes no new people)" in text
    assert "Started: 2026-12-01 (24 days ago)" in text
    planned = trial(start_date=date(2027, 1, 4), start_date_type="ESTIMATED")
    assert "Planned start: 2027-01-04 (in 10 days)" in scoring.text(planned, TODAY)
    assert "Started: None." in scoring.text(trial(start_date=None), TODAY)
    assert scoring.MEANING_OF_STATUS.keys() == scoring.TYPE_OF_STATUS.keys()


@pytest.mark.parametrize("values, expected", [
    (dict(status="NOT_YET_RECRUITING", start_date=date(2027, 1, 15)), ("planned", "high", 5)),
    (dict(status="NOT_YET_RECRUITING", start_date=date(2026, 11, 1)), ("planned", "high", 5)),
    (dict(status="NOT_YET_RECRUITING", start_date=date(2027, 6, 1)), ("planned", "high", 3)),
    (dict(status="NOT_YET_RECRUITING", start_date=None), ("planned", "high", 5)),
    (dict(phases=["PHASE1", "PHASE2"]), ("running", "high", 4)),
    (dict(phases=["PHASE1"]), ("running", "low", 4)),
    (dict(start_date=date(2025, 1, 1)), ("running", "high", 2)),
    (dict(status="ACTIVE_NOT_RECRUITING"), ("running", "none", 1)),
    (dict(status="COMPLETED"), ("finished", "none", 1)),
    (dict(status="TERMINATED"), ("stopped", "none", 1)),
])
def test_the_rules_without_ai(values, expected):
    label = scoring.score_by_rules(trial(**values), TODAY)
    assert (label.type, label.relevance, label.urgency) == expected


def test_the_rules_take_every_press_release_for_company_news():
    label = scoring.score_by_rules(NEWS, TODAY)
    assert (label.type, label.relevance, label.urgency) == ("company", "none", 1)


def test_a_trial_is_loaded_as_it_was_when_it_was_labelled(db, studies):
    first = clinicaltrials.parse_study(studies[0])
    run = db.start_run("test", TODAY)
    db.save_trials([first], run)
    studies[0]["protocolSection"]["identificationModule"]["briefTitle"] = "A new title"
    second = clinicaltrials.parse_study(studies[0])
    db.save_trials([second], run)
    for version in (first, second):
        loaded = scoring.load("NCT00000001", version["content_hash"][:12])
        assert loaded["title"] == version["title"]
    with pytest.raises(LookupError, match="signals.flow"):
        scoring.load("NCT00000001", "0123456789ab")


def test_a_press_release_is_loaded_by_its_address(db):
    db.save_release(NEWS, db.start_run("test", None))
    assert scoring.load(NEWS["url"])["title"] == "A title"
    with pytest.raises(LookupError):
        scoring.load("https://example.com/unknown")
