import itertools
import os
import sys
import tempfile
from datetime import date

import pytest

# Point the app at a throwaway DB *before* anything imports app.py, since
# importing it runs init_db()/seed_db() and would otherwise touch spendly.db.
os.environ.setdefault(
    "SPENDLY_DB_PATH", os.path.join(tempfile.mkdtemp(), "session.db")
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database import db as db_module  # noqa: E402


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """Redirect database.db to a fresh, empty SQLite file for one test."""
    path = tmp_path / "test.db"
    monkeypatch.setattr(db_module, "DB_PATH", str(path))
    return path


@pytest.fixture
def app():
    from app import app as flask_app

    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture
def fresh_db(app, db_path):
    # `app` first: importing app.py seeds the session DB before db_path
    # redirects DB_PATH to a fresh file for this test.
    db_module.init_db()
    return db_path


@pytest.fixture
def seeded_db(fresh_db):
    db_module.seed_db()
    return fresh_db


@pytest.fixture
def demo_id(seeded_db):
    """Id of the seeded demo user."""
    return db_module.get_user_by_email("demo@spendly.com")["id"]


@pytest.fixture
def make_user(fresh_db):
    """Factory: create a user with a unique email and return its id."""
    counter = itertools.count(1)

    def _make(name=None, email=None, password="secret123"):
        n = next(counter)
        return db_module.create_user(
            name or f"User {n}", email or f"user{n}@example.com", password
        )

    return _make


@pytest.fixture
def add_expense(fresh_db):
    """Factory: insert an expense for `user_id` and return its id."""

    def _add(user_id, amount, category="Food", date_str=None, description=None):
        conn = db_module.get_db()
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO expenses (user_id, amount, category, date, description) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (user_id, amount, category,
                     date_str or date.today().isoformat(), description),
                )
            return cur.lastrowid
        finally:
            conn.close()

    return _add
