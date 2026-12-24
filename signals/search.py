"""The search index: cut texts into chunks, and find the records that fit a question."""
from datetime import date
from typing import Literal

from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from signals import config, openrouter, store

CHUNK_SIZE = 1200  # characters. Most trials fit in one chunk, and a chunk has one or two topics.
# How much the model gets to read. In a test with 20 diseases, the first 30 trials contained 89% of
# the right ones and the first 50 contained 98%.
MAX_TRIALS = 50
MAX_RELEASE_PARTS = 8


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


class Filters(BaseModel):
    """What a question asks for. The topic is searched by meaning, everything else with SQL.

    The model fills this in. The descriptions are part of its instructions.
    """
    model_config = ConfigDict(extra="forbid")

    trials: bool = Field(description="true if clinical trials can answer the question")
    press_releases: bool = Field(description="true if company news can answer the question")
    topic: str | None = Field(description=(
        "The disease, medicine or subject in a few words, without companies, phases, status or "
        "dates. Null if the question names no subject."))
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
            "expected to begin. first_posted: it is new or was registered. Null only if the "
            "question has no date."))
    date_from: date | None = Field(description="First day of the period in the question")
    date_to: date | None = Field(description="Last day of the period in the question")


# The start date of a trial can be real or only planned, and a question means one of the two.
DATES = {
    "started": "start_date_type = 'ACTUAL' AND start_date",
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
    conditions = ["published BETWEEN %(first_day)s AND %(last_day)s"]
    if filters.companies:
        conditions.append("company ILIKE ANY(%(company_patterns)s)")
    return " AND ".join(conditions)


def find(filters: Filters) -> tuple[list[dict], list[str]]:
    """The records that fit best, and notes that say how much of the data they are."""
    values = {
        **filters.model_dump(),
        "company_patterns": [f"%{name}%" for name in filters.companies],
        "first_day": filters.date_from or date.min,
        "last_day": filters.date_to or date.max,
        "model": config.EMBEDDING_MODEL,
        "vector": str(openrouter.embed([filters.topic])[0]) if filters.topic else None,
    }
    records, notes = [], []
    with store.connect() as conn:
        conn.row_factory = dict_row
        if filters.trials:
            found = conn.execute(trial_query(filters), values).fetchall()
            records += found[:MAX_TRIALS]
            notes.append(note("trials", len(found), MAX_TRIALS, filters))
        if filters.press_releases:
            found = conn.execute(release_query(filters), values).fetchall()
            records += found[:MAX_RELEASE_PARTS]
            notes.append(note("parts of press releases", len(found), MAX_RELEASE_PARTS, filters))
    return records, notes


def note(kind: str, total: int, limit: int, filters: Filters) -> str:
    """How much of the data was read. The model and the reader get the same sentence."""
    if total <= limit:
        return f"all {total} {kind} that fit the filters"
    if filters.topic:
        return f"the {limit} {kind} closest to the topic, out of {total}"
    return f"only the newest {limit} of {total} {kind} that fit the filters"


def trial_query(filters: Filters) -> str:
    if not filters.topic:
        return f"""SELECT * FROM trials WHERE {trial_conditions(filters)}
                   ORDER BY last_updated DESC, nct_id"""
    # A trial is as close to the topic as its closest chunk. <=> is the distance between meanings.
    return f"""SELECT trials.* FROM trials
               JOIN (SELECT source_id, min(embedding <=> %(vector)s::vector) AS distance
                     FROM chunks WHERE model = %(model)s GROUP BY source_id) AS index
                    ON source_id = nct_id
               WHERE {trial_conditions(filters)} ORDER BY distance"""


def release_query(filters: Filters) -> str:
    # Without a topic, the first part of each release is enough: it holds the main news.
    order = "embedding <=> %(vector)s::vector" if filters.topic else "published DESC"
    first_part_only = "" if filters.topic else "AND position = 0"
    return f"""SELECT url, company, title, published, text FROM press_releases
               JOIN chunks ON source_id = url AND model = %(model)s {first_part_only}
               WHERE {release_conditions(filters)} ORDER BY {order}"""
