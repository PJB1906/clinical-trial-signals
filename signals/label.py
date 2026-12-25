"""Label the 50 signals in evals/signals.csv by hand.

    python -m signals.label

Do this before you see any label from the model, because its opinion would change yours. Everything
is saved after each signal, so you can stop with q and go on later.
"""
import csv
import textwrap
from datetime import date
from pathlib import Path

from signals import scoring

FILE = Path(__file__).parent.parent / "evals" / "signals.csv"
# Urgency depends on the date. So the owner and the model both label as if it were this day.
TODAY = date(2026, 12, 25)
WIDTH = 100

QUESTIONS = {
    "type": {"1": "planned", "2": "running", "3": "finished", "4": "stopped", "5": "product",
             "6": "company"},
    "relevance": {"h": "high", "l": "low", "n": "none"},
    "urgency": {"5": "this week", "4": "this month", "3": "in the next months", "2": "no hurry",
                "1": "do not call"},
}


def read() -> list[dict]:
    with FILE.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def write(rows: list[dict]) -> None:
    with FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def first_open(rows: list[dict]) -> int:
    """The place of the first signal without labels. The number of rows if all have some."""
    return next((place for place, row in enumerate(rows) if not row["urgency"]), len(rows))


def ask_owner(name: str) -> str:
    """The key the owner types: an answer, b to go back or q to stop."""
    answers = QUESTIONS[name]
    while True:
        print(f"\n{name}:  " + "   ".join(f"{key} = {answers[key]}" for key in answers))
        key = input("> ").strip().lower()
        if key == "?":
            print(f"\n{scoring.GUIDE}")
        elif key in answers or key in ("b", "q"):
            return key
        else:
            print("Please type one of the keys, or ? to see the guide.")


def label(record: dict) -> dict | str:
    """The three labels for one signal. Or b or q, if the owner wants to go back or stop."""
    labels = {"type": scoring.TYPE_OF_STATUS.get(record.get("status"))}
    for name, answers in QUESTIONS.items():
        if labels.get(name):
            continue  # the status of a trial has already decided its type
        if name == "urgency" and labels["relevance"] == "none":
            labels[name] = "1"
            continue
        key = ask_owner(name)
        if key in ("b", "q"):
            return key
        labels[name] = key if name == "urgency" else answers[key]
    return labels


def show(row: dict, record: dict, place: int, total: int) -> None:
    print(f"\n\n{'=' * WIDTH}\nSignal {place + 1} of {total}. Imagine that today is {TODAY}.\n")
    for line in scoring.text(record).splitlines():
        print(textwrap.fill(line, WIDTH))
    if row["urgency"]:
        print(f"\nYour labels so far: {row['type']}, {row['relevance']}, {row['urgency']}")


def main() -> None:
    rows = read()
    print(scoring.GUIDE)
    print("Keys: ? shows this guide again, b goes back to the signal before, q stops.")
    place = first_open(rows)
    while place < len(rows):
        row = rows[place]
        record = scoring.load(row["signal"], row["version"])
        show(row, record, place, len(rows))
        labels = label(record)
        if labels == "q":
            break
        if labels == "b":
            place = max(place - 1, 0)
            continue
        row.update(labels)
        write(rows)
        place = first_open(rows)
    done = sum(bool(row["urgency"]) for row in rows)
    print(f"\n{done} of {len(rows)} signals are labelled and saved in {FILE.name}.")


if __name__ == "__main__":
    main()
