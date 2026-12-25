import csv

import pytest

from signals import label, scoring
from tests.test_scoring import NEWS, trial

RECORDS = {"NCT1": trial(), "https://example.com/a": NEWS, "NCT2": trial(status="COMPLETED")}
SUGGESTED = ["running,high,4", "company,none,1", "finished,none,1"]


@pytest.fixture
def owner(monkeypatch, tmp_path):
    """Types the given keys, and returns the labels that are in the file afterwards."""
    monkeypatch.setattr(label, "FILE", tmp_path / "signals.csv")
    monkeypatch.setattr(label, "SUGGESTIONS", tmp_path / "suggestions.csv")
    monkeypatch.setattr(scoring, "load", lambda signal, version: RECORDS[signal])
    empty = {"version": "", "type": "", "relevance": "", "urgency": ""}
    label.write([{"signal": signal, **empty} for signal in RECORDS])
    label.SUGGESTIONS.write_text("signal,type,relevance,urgency,reason\n" + "".join(
        f"{signal},{labels},Because\n" for signal, labels in zip(RECORDS, SUGGESTED)))

    def types(*keys):
        keys = iter(keys)
        monkeypatch.setattr("builtins.input", lambda question: next(keys))
        label.main()
        assert next(keys, None) is None, "not every key was used"
        return [",".join([row["type"], row["relevance"], row["urgency"]]) for row in label.read()]
    return types


def test_the_owner_agrees_or_corrects(owner, capsys):
    # The status of a trial decides its type, so only the press release has three questions.
    assert owner("", "c", "5", "l", "3", "c", "n") == [
        "running,high,4", "product,low,3", "finished,none,1"]
    shown = capsys.readouterr().out
    assert "Suggestion: type running, relevance high, urgency 4\n  Because" in shown
    assert "3 of 3 signals are checked and saved in signals.csv. You corrected 1." in shown


def test_the_owner_can_stop_and_go_on_later(owner):
    assert owner("", "c", "6", "q") == ["running,high,4", ",,", ",,"]
    assert owner("", "") == SUGGESTED


def test_the_owner_can_go_back(owner):
    keys = ["b", "", "b", "c", "l", "2", "q"]  # going back from the first signal stays there
    assert owner(*keys) == ["running,low,2", ",,", ",,"]


def test_going_back_while_correcting(owner):
    # From the relevance to the type, and from there to the suggestion of the same signal.
    assert owner("", "c", "6", "b", "b", "", "q") == ["running,high,4", "company,none,1", ",,"]


def test_a_wrong_key_is_asked_again(owner, capsys):
    assert owner("x", "?", "C", "7", "", "?", " H ", "5", "q")[0] == "running,high,5"
    shown = capsys.readouterr().out
    assert shown.count("Please type one of the keys") == 2
    assert shown.count(scoring.GUIDE) == 3  # at the start, and after each question mark


def test_the_50_signals_and_their_suggestions_fit_together():
    rows, suggestions = label.read(), label.read_suggestions()
    assert len(rows) == 50 and suggestions.keys() == {row["signal"] for row in rows}
    for row in [*suggestions.values(), *(row for row in rows if row["urgency"])]:
        labels = {name: row[name] for name in ("type", "relevance")}
        scoring.Label(reason="", urgency=int(row["urgency"]), **labels)
        assert (row["relevance"] == "none") == (row["urgency"] == "1")


def test_the_file_with_the_suggestions_can_be_read():
    with label.SUGGESTIONS.open(encoding="utf-8", newline="") as file:
        assert all(None not in row and all(row.values()) for row in csv.DictReader(file))
