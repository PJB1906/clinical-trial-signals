"""The search index: cut texts into chunks, and find the records that fit a question."""
from datetime import date
from typing import Literal

from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from signals import clinicaltrials, config, models, store

CHUNK_SIZE = 1200  # characters. Most trials fit in one chunk, and a chunk has one or two topics.
# How much the model gets to read. In a test with 20 diseases and a month of trials, the first 50
# contained 95% of the right ones that fit into 50 places. In a test with 27 facts from press
# releases, the first 30 parts contained all of them.
MAX_TRIALS = 50
MAX_RELEASE_PARTS = 30


def split(title: str, body: str) -> list[str]:
    """Cut a text into chunks of whole paragraphs, so that no sentence is cut in two.

    Every chunk starts with the title, because a paragraph from the middle of a text often does
    not say what the text is about.
    """
    chunks, current = [], ""
    for paragraph in body.splitlines():
        if current and len(current) + len(paragraph) > CHUNK_SIZE:
            chunks.append(current)
            current = ""
        current = f"{current}\n{paragraph}".strip()
    if current:
        chunks.append(current)
    return [f"{title}\n{chunk}" for chunk in chunks] or [title]


def chunks(title: str, conditions: list[str], body: str) -> list[str]:
    """Everything that goes into the search index for one trial or press release."""
    if not conditions:
        return split(title, body)
    diseases = f"Conditions: {', '.join(conditions)}"
    # In the full text a disease can drown in other words, such as "Efficacy and Safety of PP405 in
    # Adult Males". So the diseases also get a chunk of their own.
    return [diseases, *split(title, f"{diseases}\n{body}")]


class Filters(BaseModel):
    """What a question asks for. The topic is searched by meaning, everything else with SQL.

    The model fills this in. The descriptions are part of its instructions.
    """
    model_config = ConfigDict(extra="forbid")

    trials: bool = Field(description=(
        "true for questions about which trials exist, who runs them, or their purpose, phase, "
        "status or dates"))
    press_releases: bool = Field(description=(
        "true for questions about anything a company could have announced: results, side effects, "
        "agreements, people, plans, money. If unsure, true."))
    topic: str | None = Field(description=(
        "The disease, medicine or subject in a few words, without companies, phases, status or "
        "dates. Null if the question names no subject."))
    medical_names: list[str] = Field(description=(
        "The topic in the words that trials use: its medical names and most common forms, at most "
        "5. For heart attack: myocardial infarction, acute coronary syndrome. Empty if there is "
        "no topic."))
    trial_numbers: list[str] = Field(description="Trial numbers in the question, like NCT01234567")
    companies: list[str] = Field(description=(
        "Companies in the question, each as the shortest name that is still clear, without Inc. "
        "or Ltd. For a short name, add the full name under which it sponsors trials: GSK and "
        "GlaxoSmithKline, Johnson & Johnson and Janssen. Empty if the question names none."))
    phases: list[Literal["EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4"]] = Field(
        description="Phases in the question. A Phase 2/3 trial is found by PHASE2 and by PHASE3.")
    statuses: list[Literal[
        "NOT_YET_RECRUITING", "RECRUITING", "ENROLLING_BY_INVITATION", "ACTIVE_NOT_RECRUITING",
        "COMPLETED", "SUSPENDED", "TERMINATED", "WITHDRAWN",
    ]] = Field(description="Only if the question asks for a status")
    date_type: Literal["started", "planned_start", "first_posted", "last_updated"] | None = Field(
        description=(
            "Which date of a trial the question means. started: it has begun. planned_start: it is "
            "expected to begin. first_posted: it is new or was registered. Null if the question "
            "has no date, or is not about trials."))
    news_from_period: bool = Field(description=(
        "true only if the question asks what was announced or published in a period, such as 'What "
        "did X announce in May?' false if the period says when something else happened, such as "
        "'approved in May' or 'sales in the third quarter'."))
    latest_news: bool = Field(description="true only if the question asks for the latest news")
    date_from: date | None = Field(description="First day of the period in the question")
    date_to: date | None = Field(description="Last day of the period in the question")


# The start date of a trial can be real or only planned, and a question means one of the two.
# A few old trials have a start date without a type. They started long ago.
DATES = {
    "started": "start_date_type IS DISTINCT FROM 'ESTIMATED' AND start_date",
    "planned_start": "start_date_type = 'ESTIMATED' AND start_date",
    "first_posted": "first_posted",
    "last_updated": "last_updated",
}


def trial_conditions(filters: Filters) -> str:
    """The filters as SQL. Only these fixed texts are joined; the values are always parameters."""
    conditions = ["true"]
    if filters.trial_numbers:
        conditions.append("nct_id = ANY(%(trial_numbers)s)")
    if filters.companies:
        conditions.append("sponsor ILIKE ANY(%(company_patterns)s)")
    if filters.phases:
        conditions.append("phases && %(phases)s")
    if filters.statuses:
        conditions.append("status = ANY(%(statuses)s)")
    if filters.date_type:
        conditions.append(f"{DATES[filters.date_type]} BETWEEN %(first_day)s AND %(last_day)s")
    return " AND ".join(conditions)


def release_conditions(filters: Filters) -> str:
    conditions = ["true"]
    if filters.companies:
        conditions.append("company ILIKE ANY(%(company_patterns)s)")
    # The report about the third quarter comes out in the fourth, so a period in the question is
    # often not the time when the press release was published.
    if filters.news_from_period:
        conditions.append("published BETWEEN %(first_day)s AND %(last_day)s")
    return " AND ".join(conditions)


def find(question: str, filters: Filters) -> tuple[list[dict], list[str]]:
    """The records that fit best, and notes that say which part of the data they are."""
    values = {
        **filters.model_dump(),
        "company_patterns": [f"%{name}%" for name in filters.companies],
        "first_day": filters.date_from or date.min,
        "last_day": filters.date_to or date.max,
        "model": config.EMBEDDING_MODEL,
    }
    # A trial is about one disease, so the topic finds it best. A press release has many small
    # facts, and only the whole question says which one is meant.
    topics = [filters.topic or question, *filters.medical_names]
    vectors = [str(vector) for vector in models.embed([question, *topics])]
    values.update(question_vector=vectors[0], topic_vectors=vectors[1:])
    records, notes = [], []
    with store.connect() as conn:
        conn.row_factory = dict_row
        if filters.trials:
            found = conn.execute(trial_query(filters), values).fetchall()
            records += found[:MAX_TRIALS]
            notes.append(note("trials", len(found), MAX_TRIALS, by_date=not filters.topic))
            first_day = store.first_day(clinicaltrials.SOURCE)
            notes.append(f"The data has only trials that were updated since {first_day}.")
        if filters.press_releases:
            found = conn.execute(release_query(filters), values).fetchall()
            records += found[:MAX_RELEASE_PARTS]
            notes.append(note("parts of press releases", len(found), MAX_RELEASE_PARTS,
                              by_date=filters.latest_news))
    return records, notes


def note(kind: str, total: int, limit: int, by_date: bool) -> str:
    """How much of the data was read. The model and the reader get the same sentence."""
    if total <= limit:
        return f"All {total} {kind} that fit the filters were read."
    if by_date:
        return f"Only the newest {limit} of {total} {kind} that fit the filters were read."
    return f"The {limit} {kind} closest to the question were read, out of {total}."


def trial_query(filters: Filters) -> str:
    if not filters.topic:
        return f"""SELECT * FROM trials WHERE {trial_conditions(filters)}
                   ORDER BY last_updated DESC, nct_id"""
    # <=> is the distance between two meanings. What counts for a trial is its closest chunk to any
    # name of the topic, because people ask about hair loss and trials write alopecia.
    return f"""SELECT trials.* FROM trials
               JOIN (SELECT source_id, min(embedding <=> topic) AS distance
                     FROM chunks, unnest(%(topic_vectors)s::vector[]) AS topic
                     WHERE model = %(model)s GROUP BY source_id) AS index
                    ON source_id = nct_id
               WHERE {trial_conditions(filters)} ORDER BY distance"""


def release_query(filters: Filters) -> str:
    closest = "embedding <=> %(question_vector)s::vector"
    order = "published DESC, url, position" if filters.latest_news else closest
    return f"""SELECT url, company, title, published, text FROM press_releases
               JOIN chunks ON source_id = url AND model = %(model)s
               WHERE {release_conditions(filters)} ORDER BY {order}"""
