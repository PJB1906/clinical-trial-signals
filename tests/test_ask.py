from datetime import date

import pytest

from signals import ask, openrouter, search
from tests.test_search import data, filters, meaning  # noqa: F401

TODAY = date(2026, 12, 25)


@pytest.fixture
def model(monkeypatch):
    """A stand-in for the chat model: first the filters, then the reply. Keeps what it was sent."""
    sent = []

    def answers(question_filters, reply=None):
        replies = iter([question_filters, reply])

        def fake_ask(system, user, shape):
            sent.append(user)
            return next(replies)
        monkeypatch.setattr(openrouter, "ask", fake_ask)
        return sent
    return answers


def reply(sources, answer="Example Pharma runs NCT00000001."):
    return ask.Reply(sources=sources, answer=answer)


def test_an_answer_lists_the_records_it_used(data, model):
    model(filters(phases=["PHASE3"]), reply([1]))
    result = ask.answer("Which trials are in Phase 3?", TODAY)
    assert result.text == "Example Pharma runs NCT00000001."
    assert [ask.address(source) for source in result.sources] == [
        "https://clinicaltrials.gov/study/NCT00000001"]


def test_a_trial_named_in_the_answer_is_always_a_source(data, model):
    model(filters(), reply([1], "NCT00000001 is recruiting and NCT00000002 is not."))
    result = ask.answer("Which trials are recruiting?", TODAY)
    assert {source["nct_id"] for source in result.sources} == {"NCT00000001", "NCT00000002"}


def test_no_matching_record_means_not_found_without_asking_again(data, model):
    sent = model(filters(phases=["PHASE4"]))
    assert ask.answer("Which trials are in Phase 4?", TODAY).text == ask.NOT_FOUND
    assert len(sent) == 1


@pytest.mark.parametrize("bad_reply", [
    reply([]),  # the model found nothing in the records
    reply([1, 7]),  # record 7 was never given to the model
    reply([1], "Another trial is NCT09999999."),  # neither was this trial
])
def test_an_answer_that_is_not_tied_to_the_records_is_not_shown(data, model, bad_reply):
    model(filters(), bad_reply)
    result = ask.answer("A question", TODAY)
    assert (result.text, result.sources) == (ask.NOT_FOUND, [])


def test_the_model_is_told_how_much_it_sees(data, model, monkeypatch):
    monkeypatch.setattr(search, "MAX_TRIALS", 1)
    sent = model(filters(), reply([1], "2 trials"))
    ask.answer("How many trials are there?", TODAY)
    assert "Only the newest 1 of 2 trials that fit the filters were read." in sent[1]
    assert "only trials that were updated since 2026-12-01" in sent[1]


def test_a_record_shows_whether_the_start_is_real(data, model):
    sent = model(filters(), reply([1], "Both"))
    ask.answer("When do they start?", TODAY)
    assert "Started: 2026-12-03" in sent[1] and "Planned start: 2027-01-01" in sent[1]
