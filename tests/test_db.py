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


# --- Step 6: date-bounded helpers ---

EMPTY_STATS = {"total_spent": 0.0, "transaction_count": 0, "top_category": None}


@pytest.fixture
def dated_user(make_user, add_expense):
    """One user with expenses on fixed dates around March 2026."""
    uid = make_user()
    add_expense(uid, 5.00, "Health", "2026-02-28", "before")
    add_expense(uid, 10.00, "Food", "2026-03-01", "first-day")
    add_expense(uid, 20.00, "Transport", "2026-03-15", "mid")
    add_expense(uid, 30.00, "Bills", "2026-03-31", "last-day")
    add_expense(uid, 45.00, "Food", "2026-04-01", "after")
    return uid


def _descs(rows):
    return [r["description"] for r in rows]


def _plain(rows):
    return [dict(r) for r in rows]


def test_none_bounds_match_unfiltered_for_all_helpers(demo_id):
    assert _plain(db.get_user_expenses(demo_id, None, None)) == _plain(
        db.get_user_expenses(demo_id)
    )
    assert db.get_expense_stats(demo_id, None, None) == db.get_expense_stats(demo_id)
    assert _plain(db.get_category_breakdown(demo_id, None, None)) == _plain(
        db.get_category_breakdown(demo_id)
    )


def test_unfiltered_dated_user_sees_everything(dated_user):
    assert len(db.get_user_expenses(dated_user)) == 5
    stats = db.get_expense_stats(dated_user)
    assert stats["total_spent"] == 110.0
    assert stats["transaction_count"] == 5
    assert stats["top_category"] == "Food"


def test_date_from_only_excludes_earlier_rows(dated_user):
    rows = db.get_user_expenses(dated_user, date_from="2026-03-15")
    assert _descs(rows) == ["after", "last-day", "mid"]
    stats = db.get_expense_stats(dated_user, date_from="2026-03-15")
    assert stats["total_spent"] == 95.0
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Food"


def test_date_to_only_excludes_later_rows(dated_user):
    rows = db.get_user_expenses(dated_user, date_to="2026-03-15")
    assert _descs(rows) == ["mid", "first-day", "before"]
    stats = db.get_expense_stats(dated_user, date_to="2026-03-15")
    assert stats["total_spent"] == 35.0
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Transport"


def test_both_bounds_select_march_only(dated_user):
    rows = db.get_user_expenses(dated_user, "2026-03-01", "2026-03-31")
    assert _descs(rows) == ["last-day", "mid", "first-day"]
    stats = db.get_expense_stats(dated_user, "2026-03-01", "2026-03-31")
    assert stats["total_spent"] == 60.0
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Bills"
    breakdown = db.get_category_breakdown(dated_user, "2026-03-01", "2026-03-31")
    assert [(b["category"], b["total"]) for b in breakdown] == [
        ("Bills", 30.0),
        ("Transport", 20.0),
        ("Food", 10.0),
    ]


@pytest.mark.parametrize(
    "day, expected",
    [("2026-03-01", ["first-day"]), ("2026-03-31", ["last-day"])],
)
def test_single_day_range_is_inclusive_and_excludes_neighbours(
    dated_user, day, expected
):
    rows = db.get_user_expenses(dated_user, day, day)
    assert _descs(rows) == expected
    stats = db.get_expense_stats(dated_user, day, day)
    assert stats["transaction_count"] == 1
    breakdown = db.get_category_breakdown(dated_user, day, day)
    assert len(breakdown) == 1
    assert breakdown[0]["percent"] == 100


def test_no_match_range_returns_empty_results(dated_user):
    assert db.get_user_expenses(dated_user, "2000-01-01", "2000-01-31") == []
    assert db.get_expense_stats(dated_user, "2000-01-01", "2000-01-31") == EMPTY_STATS
    assert db.get_category_breakdown(dated_user, "2000-01-01", "2000-01-31") == []


def test_filter_excludes_other_users_expenses(dated_user, make_user, add_expense):
    other = make_user()
    add_expense(other, 999.00, "Shopping", "2026-03-15", "other-mid")
    add_expense(other, 1.00, "Other", "2026-03-01", "other-first")

    rows = db.get_user_expenses(dated_user, "2026-03-01", "2026-03-31")
    assert "other-mid" not in _descs(rows)
    assert len(rows) == 3
    stats = db.get_expense_stats(dated_user, "2026-03-01", "2026-03-31")
    assert stats["total_spent"] == 60.0
    assert stats["top_category"] == "Bills"
    cats = [b["category"] for b in db.get_category_breakdown(dated_user, "2026-03-01", "2026-03-31")]
    assert "Shopping" not in cats

    other_rows = db.get_user_expenses(other, "2026-03-01", "2026-03-31")
    assert _descs(other_rows) == ["other-mid", "other-first"]


@pytest.mark.parametrize(
    "date_from, date_to",
    [
        (None, None),
        ("2026-03-01", "2026-03-31"),
        ("2026-03-15", None),
        (None, "2026-03-15"),
        ("2026-02-28", "2026-04-01"),
        ("2026-03-01", "2026-03-15"),
    ],
)
def test_breakdown_percents_are_ints_summing_to_100(dated_user, date_from, date_to):
    breakdown = db.get_category_breakdown(dated_user, date_from, date_to)
    assert breakdown, "Expected a non-empty breakdown for this range"
    for row in breakdown:
        assert isinstance(row["percent"], int), "percent must be an int"
    assert sum(row["percent"] for row in breakdown) == 100


def test_breakdown_percents_sum_to_100_with_awkward_thirds(make_user, add_expense):
    uid = make_user()
    for cat in ("Food", "Bills", "Health"):
        add_expense(uid, 10.00, cat, "2026-05-10")
    add_expense(uid, 500.00, "Other", "2026-06-10")
    breakdown = db.get_category_breakdown(uid, "2026-05-01", "2026-05-31")
    assert [b["percent"] for b in breakdown].count(33) >= 2
    assert sum(b["percent"] for b in breakdown) == 100


@pytest.mark.parametrize(
    "date_from, date_to, expected",
    [("2026-03-01", "2026-03-31", "Bills"), (None, None, "Food")],
)
def test_stats_top_category_matches_breakdown_first(
    dated_user, date_from, date_to, expected
):
    stats = db.get_expense_stats(dated_user, date_from, date_to)
    breakdown = db.get_category_breakdown(dated_user, date_from, date_to)
    assert stats["top_category"] == expected
    assert breakdown[0]["category"] == expected


def test_same_date_rows_ordered_by_id_desc_under_filter(make_user, add_expense):
    uid = make_user()
    first = add_expense(uid, 1.00, "Food", "2026-03-10", "first")
    second = add_expense(uid, 2.00, "Food", "2026-03-10", "second")
    third = add_expense(uid, 3.00, "Food", "2026-03-10", "third")
    add_expense(uid, 4.00, "Food", "2026-03-11", "newer-day")
    assert first < second < third

    rows = db.get_user_expenses(uid, "2026-03-10", "2026-03-10")
    assert _descs(rows) == ["third", "second", "first"]
    rows = db.get_user_expenses(uid, "2026-03-01", "2026-03-31")
    assert _descs(rows) == ["newer-day", "third", "second", "first"]


def test_keyword_arguments_work_for_all_helpers(dated_user):
    rows = db.get_user_expenses(dated_user, date_from="2026-03-01", date_to="2026-03-31")
    stats = db.get_expense_stats(dated_user, date_from="2026-03-01", date_to="2026-03-31")
    breakdown = db.get_category_breakdown(
        dated_user, date_from="2026-03-01", date_to="2026-03-31"
    )
    assert len(rows) == 3
    assert stats["transaction_count"] == 3
    assert [b["category"] for b in breakdown][0] == "Bills"


def test_sql_injection_in_bounds_is_harmless(dated_user):
    rows = db.get_user_expenses(dated_user, "2026-03-01'; DROP TABLE expenses;--", None)
    assert isinstance(rows, list)
    assert len(db.get_user_expenses(dated_user)) == 5
