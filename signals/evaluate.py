"""Ask the questions in evals/questions.toml and compare the answers with the known ones.

    python -m signals.evaluate

This calls the AI models, so it costs a little money. The tests in tests/ do not.
"""
import re
import tomllib
from pathlib import Path

from signals import ask, config, store

QUESTIONS = Path(__file__).parent.parent / "evals" / "questions.toml"


def load_questions() -> list[dict]:
    return tomllib.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]


def problems(question: dict, result: ask.Answer) -> list[str]:
    """What is wrong with an answer. An empty list means it is completely right."""
    right = sources(question.get("right_sources"))
    if not right:
        return [] if result.text == ask.NOT_FOUND else ["should have said: not found"]

    given = {source.get("url") or source["nct_id"] for source in result.sources}
    found = [f"missing source: {source}" for source in sorted(right - given)]
    wrong = given - right - sources(question.get("also_fine"))
    found += [f"wrong source: {source}" for source in sorted(wrong)]
    for pattern in question.get("must_say", []):
        pattern = pattern.replace("{count}", str(len(right)))
        if not re.search(pattern, result.text, re.IGNORECASE):
            found.append(f"does not say: {pattern}")
    return found


def sources(sql: str | None) -> set[str]:
    """The known sources. They are found with SQL, so they stay right when new data arrives."""
    if sql is None:
        return set()
    with store.connect() as conn:
        return {source for (source,) in conn.execute(sql)}


if __name__ == "__main__":
    questions = load_questions()
    score = 0
    for question in questions:
        result = ask.answer(question["question"])
        found = problems(question, result)
        score += not found
        print(f"\n{'WRONG' if found else 'RIGHT'}  {question['question']}\n  {result.text}")
        for problem in found:
            print(f"  -> {problem}")
    models = f"{config.CHAT_MODEL} and {config.EMBEDDING_MODEL}"
    print(f"\n{score} of {len(questions)} right, with {models}")
