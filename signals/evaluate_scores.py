"""Let the model label the same signals and compare its labels with the owner's.

    python -m signals.evaluate_scores

There are two versions of the instructions, and simple rules without AI for comparison. For 50
signals the model is asked 100 times, which costs about 3 cents and takes a few minutes.
"""
import csv
import sys
from collections import Counter
from functools import partial
from pathlib import Path

import anthropic
from pydantic import ValidationError

from signals import config, label, models, scoring

RESULTS = Path(__file__).parent.parent / "evals" / "model_labels.csv"
WAYS = {
    "rules": scoring.score_by_rules,
    "short": partial(scoring.score, prompt="short"),
    "guide": partial(scoring.score, prompt="guide"),
}
CLASSES = {
    "type": ["planned", "running", "finished", "stopped", "product", "company"],
    "relevance": ["high", "low", "none"],
    "urgency": ["5", "4", "3", "2", "1"],
}


def label_all(score, records: list[dict]) -> list[dict]:
    """One set of labels for each signal. A reply in a wrong shape counts as a wrong answer."""
    labels = []
    for record in records:
        try:
            labels.append(score(record, label.TODAY).model_dump())
        except (ValidationError, models.NoAnswer) as error:
            labels.append({**dict.fromkeys(CLASSES, "no answer"), "reason": str(error)[:200]})
        print(".", end="", flush=True)
    return labels


def table(name: str, owner: list[str], other: list[str]) -> str:
    """For each class: how many of the owner's labels were matched, and what came instead."""
    right = sum(mine == theirs for mine, theirs in zip(owner, other))
    lines = [f"{name}: {right} of {len(owner)} right"]
    for value in CLASSES[name]:
        given = Counter(theirs for mine, theirs in zip(owner, other) if mine == value)
        if given:
            wrong = ", ".join(f"{given[key]} {key}" for key in given if key != value)
            lines.append(f"  {value:9}{given[value]:3} of {given.total():2}"
                         + (f"   instead: {wrong}" if wrong else ""))
    return "\n".join(lines)


def compare(rows: list[dict], labels: list[dict]) -> str:
    tables = []
    for name in CLASSES:
        pairs = [(row[name], str(other[name])) for row, other in zip(rows, labels)
                 # The type of a trial comes from its status, so only press releases are a test.
                 if name != "type" or row["signal"].startswith("http")]
        tables.append(table(name, *zip(*pairs)))
    return "\n".join(tables)


def differences(rows: list[dict], labels: list[dict]) -> str:
    """Every signal with another label than the owner's, and the reason the model gave."""
    lines = []
    for row, other in zip(rows, labels):
        wrong = [f"{name}: you {row[name]}, it says {other[name]}"
                 for name in CLASSES if row[name] != str(other[name])]
        if wrong:
            lines.append(f"  {row['signal']}  {'; '.join(wrong)}")
            lines += [f"    {other['reason']}"] if other["reason"] else []  # rules give none
    return "\n".join(lines)


def main() -> None:
    rows = [row for row in label.read() if row["urgency"]]
    if len(rows) < label.ENOUGH:
        sys.exit(f"Label at least {label.ENOUGH} signals by hand first, with "
                 f"python -m signals.label. So far there are {len(rows)}.")
    records = [scoring.load(row["signal"], row["version"]) for row in rows]
    results = []
    for way, score in WAYS.items():
        labels = label_all(score, records)
        print(f"\n\n=== {way} ===\n{compare(rows, labels)}\n\n{differences(rows, labels)}\n")
        results += [{"way": way, "signal": row["signal"], **other}
                    for row, other in zip(rows, labels)]
    with RESULTS.open("w", encoding="utf-8", newline="") as file:
        columns = ["way", "signal", *CLASSES, "reason"]
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(f"Model: {config.CHAT_MODEL}. All labels and reasons are in {RESULTS.name}.")


if __name__ == "__main__":
    try:
        main()
    except (anthropic.AnthropicError, LookupError, ValueError) as error:
        sys.exit(str(error))  # for example: a missing key, or no credit left
