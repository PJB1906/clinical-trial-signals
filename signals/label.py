"""Label the 50 signals in evals/signals.csv by hand.

    python -m signals.label

Do this before you see any label from the model, because its opinion would change yours. Everything
is saved after each signal, so you can stop with q and go on later. 30 signals are enough for a
first score, and all 50 make it more exact.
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
ENOUGH = 30  # with fewer, most classes would have only one or two examples

# For each key: the label, and the guide in short, so that nobody has to scroll up.
QUESTIONS = {
    "type": {
        "1": ("planned", "a trial that has not started yet"),
        "2": ("running", "a trial that has started"),
        "3": ("finished", "a trial that has ended, or its results"),
        "4": ("stopped", "a trial that was stopped early, paused or cancelled"),
        "5": ("product", "an approval, a price or the right to sell a medicine"),
        "6": ("company", "money, shares, people or meetings"),
    },
    "relevance": {
        "h": ("high", "needs many people or hospitals, or people who are hard to find"),
        "l": ("low", "looks for people, but the trial is small or simple"),
        "n": ("none", "looks for nobody, or the news is not about a trial"),
    },
    "urgency": {
        "5": ("5", "call this week: starts in the next 3 months, or should have started already"),
        "4": ("4", "call this month: started in the last 3 months"),
        "3": ("3", "call in the next months: starts later, or has no date yet"),
        "2": ("2", "no hurry: started more than 3 months ago and still takes people"),
        "1": ("1", "do not call"),
    },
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
        print(f"\n{name}?")
        for key, (value, meaning) in answers.items():
            print(f"  {key}  {value:9} {meaning}" if key != value else f"  {key}  {meaning}")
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
    first = True
    for name, answers in QUESTIONS.items():
        if labels.get(name):
            continue  # the status of a trial has already decided its type
        if name == "urgency" and labels["relevance"] == "none":
            labels[name] = "1"
            continue
        key = ask_owner(name)
        if key == "b" and not first:
            return label(record)  # correct this signal, not the one before
        if key in ("b", "q"):
            return key
        labels[name] = answers[key][0]
        first = False
    return labels


def show(row: dict, record: dict, place: int, total: int) -> None:
    print(f"\n\n{'=' * WIDTH}\nSignal {place + 1} of {total} ({ENOUGH} are enough). "
          f"Imagine that today is {TODAY}.\n")
    for line in scoring.text(record, TODAY).splitlines():
        print(textwrap.fill(line, WIDTH))
    if row["urgency"]:
        print(f"\nYour labels so far: {row['type']}, {row['relevance']}, {row['urgency']}")


def main() -> None:
    rows = read()
    print(scoring.GUIDE)
    print("Keys: ? shows this guide again, b goes back to correct something, q stops.")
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
    print(f"\n{done} of {len(rows)} signals are labelled and saved in {FILE.name}. "
          + ("That is enough for a score." if done >= ENOUGH else f"A score needs {ENOUGH}."))


if __name__ == "__main__":
    main()
