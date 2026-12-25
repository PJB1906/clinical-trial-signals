from datetime import date

import pytest

from signals import clinicaltrials, config, models, search

# Two made-up directions of meaning, so that the tests need no AI model.
ASTHMA, DEVICE = [1.0, 0.0], [0.0, 1.0]
NEWS = "https://example.com/a"


def filters(**values):
    empty = dict(trials=True, press_releases=False, topic=None, medical_names=[],
                 trial_numbers=[], companies=[], phases=[], statuses=[], date_type=None,
                 news_from_period=False, latest_news=False, date_from=None, date_to=None)
    return search.Filters(**{**empty, **values})


@pytest.fixture
def data(db, studies):
    """Trial 1: asthma, Phase 3, started. Trial 2: a device, planned. And one press release."""
    run = db.start_run(clinicaltrials.SOURCE, date(2026, 12, 1))
    db.finish_run(run, {"new": 2, "changed": 0, "unchanged": 0, "skipped": 0})
    db.save_trials([clinicaltrials.parse_study(study) for study in studies[:2]], run)
    db.save_release({"url": NEWS, "company": "Example Pharma AB", "title": "News",
                     "published": date(2026, 12, 8), "body": "Text"}, run)
    model = config.EMBEDDING_MODEL
    db.save_chunks("NCT00000001", [("asthma", ASTHMA)], model)
    db.save_chunks("NCT00000002", [("device", DEVICE)], model)
    db.save_chunks(NEWS, [("start", DEVICE), ("asthma", ASTHMA)], model)


@pytest.fixture(autouse=True)
def meaning(monkeypatch):
    """A stand-in for the embedding model that knows only two subjects. The rest is a bad guess."""
    monkeypatch.setattr(models, "embed", lambda texts: [
        ASTHMA if "asthma" in text else DEVICE if "device" in text else [0.6, 0.8]
        for text in texts])


def found(question="A question", **values):
    records, _ = search.find(question, filters(**values))
    return [record.get("nct_id") or record["text"] for record in records]


def test_a_short_text_is_one_chunk_with_its_title():
    assert search.split("Title", "One paragraph.\nAnother.") == ["Title\nOne paragraph.\nAnother."]


def test_a_long_text_is_cut_between_paragraphs_and_loses_nothing():
    paragraphs = [f"Paragraph {number}. " + "word " * 60 for number in range(12)]
    chunks = search.split("Title", "\n".join(paragraphs))
    assert len(chunks) > 1 and all(chunk.startswith("Title\n") for chunk in chunks)
    assert all(len(chunk) <= search.CHUNK_SIZE + len("Title\n") for chunk in chunks)
    lines = [line for chunk in chunks for line in chunk.split("\n")[1:]]
    assert lines == [paragraph.strip() for paragraph in paragraphs]


def test_the_diseases_of_a_trial_also_get_a_chunk_of_their_own():
    assert search.chunks("Title", ["Asthma", "COPD"], "Summary") == [
        "Conditions: Asthma, COPD", "Title\nConditions: Asthma, COPD\nSummary"]
    assert search.chunks("News", [], "Text") == ["News\nText"]


def test_a_text_without_a_body_is_still_searchable():
    assert search.split("Only a title", "") == ["Only a title"]


@pytest.mark.parametrize("values, right", [
    (dict(phases=["PHASE3"]), ["NCT00000001"]),
    (dict(companies=["example dev"]), ["NCT00000002"]),
    (dict(statuses=["RECRUITING"]), ["NCT00000001"]),
    (dict(trial_numbers=["NCT00000002"]), ["NCT00000002"]),
    (dict(date_type="first_posted", date_from="2026-12-01", date_to="2026-12-31"), ["NCT00000001"]),
    (dict(date_type="last_updated", date_from="2026-12-21"), ["NCT00000002"]),
    (dict(phases=["PHASE3"], companies=["example dev"]), []),
])
def test_each_filter(data, values, right):
    assert found(**values) == right


def test_a_planned_start_is_not_a_start(data):
    winter = dict(date_from="2026-12-01", date_to="2027-01-31")
    assert found(date_type="started", **winter) == ["NCT00000001"]
    assert found(date_type="planned_start", **winter) == ["NCT00000002"]


def test_an_old_trial_without_a_date_type_has_started(data, db):
    with db.connect() as conn:
        conn.execute("UPDATE trials SET start_date = '2013-09-01', start_date_type = NULL"
                     " WHERE nct_id = 'NCT00000002'")
    assert found(date_type="started", date_to="2020-01-01") == ["NCT00000002"]
    assert found(date_type="planned_start", date_to="2020-01-01") == []


def test_trials_are_searched_by_topic_and_releases_by_the_whole_question(data):
    assert found(topic="asthma") == ["NCT00000001", "NCT00000002"]
    assert found(topic="a device") == ["NCT00000002", "NCT00000001"]
    news = dict(trials=False, press_releases=True, topic="a device")
    assert found("What about asthma?", **news) == ["asthma", "start"]


def test_the_medical_name_finds_what_the_everyday_word_does_not(data):
    assert found(topic="short of breath") == ["NCT00000002", "NCT00000001"]
    assert found(topic="short of breath", medical_names=["asthma"])[0] == "NCT00000001"
    assert found(topic="asthma", medical_names=["short of breath"])[0] == "NCT00000001"


def test_a_trial_is_as_close_as_its_closest_chunk(data, db):
    chunks = [("asthma", ASTHMA), ("something very different", [-1.0, 0.0])]
    db.save_chunks("NCT00000001", chunks, config.EMBEDDING_MODEL)
    assert found(topic="asthma") == ["NCT00000001", "NCT00000002"]


def test_a_period_filters_news_only_if_the_question_is_about_that_news(data):
    news = dict(trials=False, press_releases=True, date_from="2026-07-01", date_to="2026-09-30")
    # "What were the sales in the third quarter?" The report came out later.
    assert len(found(**news, companies=["Example Pharma"])) == 2
    # "What was announced in the third quarter?"
    assert found(**news, news_from_period=True) == []
    assert found(**news, companies=["Another"]) == []


def test_the_latest_news_is_sorted_by_date(data, db):
    run = db.start_run("test", None)
    db.save_release({"url": "https://example.com/b", "company": "Example Pharma AB", "title": "New",
                     "published": date(2026, 12, 20), "body": "Text"}, run)
    db.save_chunks("https://example.com/b", [("newest", ASTHMA)], config.EMBEDDING_MODEL)
    news = dict(trials=False, press_releases=True, latest_news=True)
    assert found(**news) == ["newest", "start", "asthma"]


def test_the_notes_say_which_part_of_the_data_was_read(data, monkeypatch):
    notes = lambda **values: search.find("A question", filters(**values))[1]
    coverage = "The data has only trials that were updated since 2026-12-01."
    assert notes() == ["All 2 trials that fit the filters were read.", coverage]
    monkeypatch.setattr(search, "MAX_TRIALS", 1)
    assert notes()[0] == "Only the newest 1 of 2 trials that fit the filters were read."
    assert notes(topic="asthma")[0] == "The 1 trials closest to the question were read, out of 2."
    assert notes(trials=False, press_releases=True) == [
        "All 2 parts of press releases that fit the filters were read."]


def test_a_value_from_the_model_can_never_become_sql(data, db):
    assert found(companies=["x'; DROP TABLE trials; --"]) == []
    assert len(found()) == 2
