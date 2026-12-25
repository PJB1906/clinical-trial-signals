import pytest

from signals import label, scoring
from tests.test_scoring import NEWS, trial

RECORDS = {"NCT1": trial(), "https://example.com/a": NEWS, "NCT2": trial(status="COMPLETED")}


@pytest.fixture
def owner(monkeypatch, tmp_path):
    """Types the given keys, and returns the labels that are in the file afterwards."""
    monkeypatch.setattr(label, "FILE", tmp_path / "signals.csv")
    monkeypatch.setattr(scoring, "load", lambda signal, version: RECORDS[signal])
    empty = {"version": "", "type": "", "relevance": "", "urgency": ""}
    label.write([{"signal": signal, **empty} for signal in RECORDS])

    def types(*keys):
        keys = iter(keys)
        monkeypatch.setattr("builtins.input", lambda question: next(keys))
        label.main()
        assert next(keys, None) is None, "not every key was used"
        return [",".join([row["type"], row["relevance"], row["urgency"]]) for row in label.read()]
    return types


def test_all_signals_are_labelled(owner):
    # Trial 1: relevance and urgency. Press release: all three. Trial 2: only the relevance.
    assert owner("h", "4", "5", "l", "3", "n") == [
        "running,high,4", "product,low,3", "finished,none,1"]


def test_the_owner_can_stop_and_go_on_later(owner):
    assert owner("h", "4", "6", "q") == ["running,high,4", ",,", ",,"]
    assert owner("6", "n", "n") == ["running,high,4", "company,none,1", "finished,none,1"]


def test_the_owner_can_go_back_and_correct(owner):
    keys = ["b", "h", "4", "b", "l", "2", "q"]  # going back from the first signal stays there
    assert owner(*keys) == ["running,low,2", ",,", ",,"]


def test_going_back_inside_a_signal_asks_the_same_signal_again(owner):
    assert owner("h", "4", "5", "b", "6", "h", "b", "5", "l", "3", "q") == [
        "running,high,4", "product,low,3", ",,"]


def test_the_owner_is_told_when_it_is_enough(owner, capsys, monkeypatch):
    monkeypatch.setattr(label, "ENOUGH", 2)
    owner("n", "q")
    assert "1 of 3 signals are labelled" in (shown := capsys.readouterr().out)
    assert "A score needs 2." in shown
    owner("6", "n", "q")
    assert "2 of 3 signals are labelled" in (shown := capsys.readouterr().out)
    assert "That is enough" in shown


def test_a_wrong_key_is_asked_again(owner, capsys):
    assert owner("7", "", "?", " H ", "4", "q")[0] == "running,high,4"
    shown = capsys.readouterr().out
    assert shown.count("Please type one of the keys") == 2
    assert shown.count(scoring.GUIDE) == 2  # at the start, and after the question mark


def test_the_50_signals_are_different_and_their_labels_are_known():
    rows = label.read()
    assert len({row["signal"] for row in rows}) == len(rows) == 50
    for row in rows:
        if row["urgency"]:
            scoring.Label(reason="", type=row["type"], relevance=row["relevance"],
                          urgency=int(row["urgency"]))
