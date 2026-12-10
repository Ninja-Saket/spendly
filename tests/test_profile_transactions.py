"""Step 5 — Transaction history helper tests for the profile page."""

from datetime import date

from database.db import SEED_EXPENSES, get_user_expenses

CONTRACT_KEYS = {"id", "date", "description", "category", "amount"}


def test_demo_has_all_seeded_expenses(demo_id):
    rows = get_user_expenses(demo_id)
    assert len(rows) == len(SEED_EXPENSES) == 8
    assert {r["description"] for r in rows} == {e[3] for e in SEED_EXPENSES}


def test_rows_are_plain_dicts_with_contract_keys(demo_id):
    rows = get_user_expenses(demo_id)
    assert rows
    for r in rows:
        assert type(r) is dict
        assert set(r.keys()) == CONTRACT_KEYS


def test_ordered_newest_date_first(demo_id):
    rows = get_user_expenses(demo_id)
    expected = [e[3] for e in sorted(SEED_EXPENSES, key=lambda e: e[0], reverse=True)]
    assert [r["description"] for r in rows] == expected


def test_values_match_seed(demo_id):
    today = date.today()
    by_desc = {r["description"]: r for r in get_user_expenses(demo_id)}
    for day, amount, category, description in SEED_EXPENSES:
        row = by_desc[description]
        assert row["date"] == today.replace(day=day).isoformat()
        assert row["amount"] == amount
        assert row["category"] == category


def test_dates_are_iso_strings(demo_id):
    for r in get_user_expenses(demo_id):
        assert isinstance(r["date"], str)
        date.fromisoformat(r["date"])


def test_same_date_tiebreak_newest_id_first(make_user, add_expense):
    user_id = make_user()
    first = add_expense(user_id, 10.0, date_str="2026-01-15", description="first")
    second = add_expense(user_id, 20.0, date_str="2026-01-15", description="second")
    assert second > first
    assert [r["id"] for r in get_user_expenses(user_id)] == [second, first]


def test_user_isolation(demo_id, make_user, add_expense):
    other = make_user()
    other_ids = {
        add_expense(other, 5.0, description="other a"),
        add_expense(other, 7.5, category="Bills", description="other b"),
    }
    demo_ids = {r["id"] for r in get_user_expenses(demo_id)}
    assert demo_ids.isdisjoint(other_ids)
    assert len(demo_ids) == len(SEED_EXPENSES)
    assert {r["id"] for r in get_user_expenses(other)} == other_ids


def test_empty_user_returns_empty_list(make_user):
    assert get_user_expenses(make_user()) == []


def test_unknown_user_returns_empty_list(fresh_db):
    assert get_user_expenses(9999) == []


def test_null_description_is_none(make_user, add_expense):
    user_id = make_user()
    add_expense(user_id, 3.0)
    rows = get_user_expenses(user_id)
    assert len(rows) == 1
    assert rows[0]["description"] is None
