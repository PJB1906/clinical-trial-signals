import csv

import pytest

from signals import evaluate_scores, label, models, scoring
from tests.test_scoring import NEWS, TODAY, trial

RECORDS = {"NCT1": trial(), "https://example.com/a": NEWS}


@pytest.fixture
def signals(monkeypatch, tmp_path):
    monkeypatch.setattr(label, "FILE", tmp_path / "signals.csv")
    monkeypatch.setattr(label, "ENOUGH", 2)
    monkeypatch.setattr(evaluate_scores, "RESULTS", tmp_path / "model_labels.csv")
    monkeypatch.setattr(scoring, "load", lambda signal, version: RECORDS[signal])
    label.write([
        {"signal": "NCT1", "version": "", "type": "running", "relevance": "high", "urgency": "4"},
        {"signal": "https://example.com/a", "version": "", "type": "product", "relevance": "none",
         "urgency": "1"}])


def test_each_class_is_counted_on_its_own():
    owner = ["high", "high", "high", "low", "none"]
    other = ["high", "low", "low", "low", "high"]
    assert evaluate_scores.table("relevance", owner, other).splitlines() == [
        "relevance: 2 of 5 right",
        "  high       1 of  3   instead: 2 low",
        "  low        1 of  1",
        "  none       0 of  1   instead: 1 high"]


def test_the_model_is_not_asked_before_enough_is_labelled(signals, monkeypatch):
    rows = label.read()
    rows[1]["urgency"] = ""
    label.write(rows)
    monkeypatch.setattr(models, "ask", lambda *arguments: pytest.fail("the model was asked"))
    with pytest.raises(SystemExit, match="at least 2 signals .* there are 1"):
        evaluate_scores.main()


def test_signals_without_a_label_are_left_out(signals, monkeypatch, capsys):
    rows = label.read()
    label.write([*rows, {**rows[0], "type": "", "relevance": "", "urgency": ""}])
    monkeypatch.setattr(evaluate_scores, "WAYS", {"rules": scoring.score_by_rules})
    evaluate_scores.main()
    assert "relevance: 2 of 2 right" in capsys.readouterr().out


def test_all_ways_are_compared_and_saved(signals, monkeypatch, capsys):
    def fake_ask(system, user, shape):
        if scoring.GUIDE in system:
            return shape(reason="Good", type="product", relevance="none", urgency=1)
        raise models.NoAnswer("Claude did not give a full answer: refusal")

    monkeypatch.setattr(models, "ask", fake_ask)
    evaluate_scores.main()
    rules, short, guide = capsys.readouterr().out.split("=== ")[1:]
    assert "relevance: 2 of 2 right" in rules and "urgency: 2 of 2 right" in rules
    # Only the press release is a test of the type, because the status of the trial gives it away.
    assert "type: 0 of 1 right" in rules and "type: 1 of 1 right" in guide
    assert "relevance: 0 of 2 right" in short and "instead: 1 no answer" in short
    assert "relevance: 1 of 2 right" in guide and "instead: 1 none" in guide
    assert "NCT1  relevance: you high, it says none; urgency: you 4, it says 1\n    Good" in guide
    assert "https" not in guide  # both labelled it the same
    with evaluate_scores.RESULTS.open(encoding="utf-8") as file:
        saved = list(csv.DictReader(file))
    assert [row["way"] for row in saved] == ["rules"] * 2 + ["short"] * 2 + ["guide"] * 2
    assert saved[2]["reason"].endswith("refusal") and saved[4]["reason"] == "Good"


def test_everyone_labels_as_if_it_were_the_same_day(signals, monkeypatch):
    days = set()
    monkeypatch.setattr(models, "ask", lambda *arguments: pytest.fail("not needed"))
    evaluate_scores.label_all(
        lambda record, today: days.add(today) or scoring.score_by_rules(record, today),
        list(RECORDS.values()))
    assert days == {TODAY}
