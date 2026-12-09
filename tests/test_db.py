import os
import re
import sqlite3
from datetime import date

import pytest
from werkzeug.security import check_password_hash

from database import db
from database.db import CATEGORIES, get_db, init_db, seed_db


@pytest.fixture
def seeded(db_path):
    init_db()
    seed_db()
    conn = get_db()
    yield conn
    conn.close()


def test_get_db_row_factory_and_foreign_keys(db_path):
    conn = get_db()
    try:
        assert conn.row_factory is sqlite3.Row
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_init_db_creates_tables_with_expected_columns(db_path):
    init_db()
    conn = get_db()
    try:
        users = {r["name"]: r for r in conn.execute("PRAGMA table_info(users)")}
        expenses = {
            r["name"]: r for r in conn.execute("PRAGMA table_info(expenses)")
        }
    finally:
        conn.close()

    assert set(users) == {"id", "name", "email", "password_hash", "created_at"}
    assert set(expenses) == {
        "id", "user_id", "amount", "category", "date", "description", "created_at",
    }
    for col in ("name", "email", "password_hash"):
        assert users[col]["notnull"] == 1
    for col in ("user_id", "amount", "category", "date"):
        assert expenses[col]["notnull"] == 1
    assert expenses["description"]["notnull"] == 0
    assert expenses["amount"]["type"] == "REAL"


def test_init_db_is_idempotent(db_path):
    init_db()
    init_db()
    assert os.path.exists(db_path)


def test_seed_creates_demo_data(seeded):
    users = seeded.execute("SELECT * FROM users").fetchall()
    assert len(users) == 1
    user = users[0]
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert user["created_at"] is not None

    expenses = seeded.execute("SELECT * FROM expenses").fetchall()
    assert len(expenses) == 8
    assert {e["category"] for e in expenses} == set(CATEGORIES)
    assert all(e["user_id"] == user["id"] for e in expenses)
    assert all(e["created_at"] is not None for e in expenses)


def test_seed_dates_are_iso_and_in_current_month(seeded):
    month_prefix = date.today().strftime("%Y-%m")
    for row in seeded.execute("SELECT date FROM expenses"):
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"])
        assert row["date"].startswith(month_prefix)


def test_seed_amounts_stored_as_real(seeded):
    types = {r[0] for r in seeded.execute("SELECT typeof(amount) FROM expenses")}
    assert types == {"real"}


def test_seed_is_idempotent(db_path):
    init_db()
    seed_db()
    seed_db()
    conn = get_db()
    try:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 8
    finally:
        conn.close()


def test_password_is_hashed(seeded):
    row = seeded.execute(
        "SELECT password_hash FROM users WHERE email = ?", ("demo@spendly.com",)
    ).fetchone()
    assert row["password_hash"] != "demo123"
    assert check_password_hash(row["password_hash"], "demo123")


def test_duplicate_email_rejected(seeded):
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Someone", "demo@spendly.com", "x"),
        )


def test_expense_with_invalid_user_rejected(seeded):
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO expenses (user_id, amount, category, date) "
            "VALUES (?, ?, ?, ?)",
            (9999, 10.0, "Food", date.today().isoformat()),
        )


def test_app_starts_with_isolated_db(client):
    assert client.get("/").status_code == 200
    assert db.DB_PATH != os.path.join(db.BASE_DIR, "spendly.db")
    assert os.path.exists(db.DB_PATH)


def test_get_user_by_id_returns_user(seeded):
    demo = db.get_user_by_email("demo@spendly.com")
    user = db.get_user_by_id(demo["id"])
    assert set(user.keys()) == {"id", "name", "email", "created_at"}
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"


def test_get_user_by_id_unknown_returns_none(seeded):
    assert db.get_user_by_id(9999) is None
