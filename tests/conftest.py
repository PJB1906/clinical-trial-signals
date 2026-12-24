import json
import os
from pathlib import Path

import pytest

# Tests empty their tables, so they use their own database and never the real one.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql://signals:signals@localhost:5432/signals_test"
)

from signals import store  # noqa: E402


@pytest.fixture
def studies():
    path = Path(__file__).parent / "fixtures" / "page.json"
    return json.loads(path.read_text(encoding="utf-8"))["studies"]


@pytest.fixture
def db():
    store.create_tables()
    with store.connect() as conn:
        assert conn.info.dbname.endswith("_test"), "refusing to empty a real database"
        conn.execute("TRUNCATE trials, trial_versions, runs RESTART IDENTITY CASCADE")
    return store
