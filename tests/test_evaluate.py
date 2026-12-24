import pytest

from signals import ask, evaluate
from tests.test_search import data  # noqa: F401

QUESTION = {
    "question": "Which trials study asthma?",
    "right_sources": "SELECT nct_id FROM trials WHERE conditions::text ~* 'asthma'",
    "also_fine": "SELECT nct_id FROM trials WHERE title ~ 'device'",
    "must_say": ["\\b{count} trial"],
}
FIRST, SECOND = {"nct_id": "NCT00000001"}, {"nct_id": "NCT00000002"}


@pytest.mark.parametrize("text, sources, problems", [
    ("1 trial", [FIRST], []),
    ("1 trial", [FIRST, SECOND], []),
    ("1 trial", [SECOND], ["missing source: NCT00000001"]),
    ("1 trial", [FIRST, {"url": "https://example.com/a"}], ["wrong source: https://example.com/a"]),
    ("2 trials", [FIRST], ["does not say: \\b1 trial"]),
])
def test_an_answer_is_compared_with_the_known_one(data, text, sources, problems):
    assert evaluate.problems(QUESTION, ask.Answer(text, sources)) == problems


def test_a_question_without_an_answer_must_get_not_found(data):
    question = {"question": "Who won?"}
    assert evaluate.problems(question, ask.Answer(ask.NOT_FOUND)) == []
    guess = ask.Answer("They did", [FIRST])
    assert evaluate.problems(question, guess) == ["should have said: not found"]


def test_the_15_questions_can_be_checked(db):
    questions = evaluate.load_questions()
    assert len(questions) == 15
    for question in questions:
        evaluate.sources(question.get("right_sources")), evaluate.sources(question.get("also_fine"))
    assert sum("right_sources" not in question for question in questions) == 3
