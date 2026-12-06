import os
import sys
import tempfile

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
