import json
import os
from pathlib import Path

import pytest

# Tests empty their tables, so they use their own database and never the real one.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql://signals:signals@localhost:5432/signals_test"
)

from signals import store  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def studies():
    return json.loads((FIXTURES / "page.json").read_text(encoding="utf-8"))["studies"]


@pytest.fixture
def saved_page():
    """A company's page with its real structure and made-up text."""
    return lambda name: (FIXTURES / name).read_bytes()


@pytest.fixture
def db():
    store.create_tables()
    with store.connect() as conn:
        assert conn.info.dbname.endswith("_test"), "refusing to empty a real database"
        tables = "trials, trial_versions, press_releases, chunks, runs, scores"
        conn.execute(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
    return store
