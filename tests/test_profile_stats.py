"""Step 5 — Summary stats helper tests for the profile page."""

from database.db import SEED_EXPENSES, get_expense_stats

EMPTY_STATS = {"total_spent": 0.0, "transaction_count": 0, "top_category": None}


def test_seeded_stats(demo_id):
    assert get_expense_stats(demo_id) == {
        "total_spent": 315.89,
        "transaction_count": 8,
        "top_category": "Bills",
    }


def test_total_matches_seed_sum(demo_id):
    expected = round(sum(amount for _, amount, _, _ in SEED_EXPENSES), 2)
    assert get_expense_stats(demo_id)["total_spent"] == expected


def test_types(demo_id):
    stats = get_expense_stats(demo_id)
    assert isinstance(stats["total_spent"], float)
    assert isinstance(stats["transaction_count"], int)
    assert isinstance(stats["top_category"], str)


def test_total_rounded_to_2dp(make_user, add_expense):
    user_id = make_user()
    add_expense(user_id, 0.1)
    add_expense(user_id, 0.2)
    assert get_expense_stats(user_id)["total_spent"] == 0.3


def test_empty_user(make_user):
    stats = get_expense_stats(make_user())
    assert stats == EMPTY_STATS
    assert isinstance(stats["total_spent"], float)


def test_unknown_user(fresh_db):
    stats = get_expense_stats(9999)
    assert stats == EMPTY_STATS
    assert isinstance(stats["total_spent"], float)


def test_top_category_by_total_not_count(make_user, add_expense):
    user_id = make_user()
    for _ in range(3):
        add_expense(user_id, 10, category="Food")
    add_expense(user_id, 50, category="Bills")
    assert get_expense_stats(user_id)["top_category"] == "Bills"


def test_top_category_tie_broken_by_name(make_user, add_expense):
    user_id = make_user()
    add_expense(user_id, 50, category="Transport")
    add_expense(user_id, 50, category="Food")
    assert get_expense_stats(user_id)["top_category"] == "Food"


def test_top_category_tie_survives_float_noise(make_user, add_expense):
    # 0.1 + 0.2 == 0.30000000000000004 in floating point; after rounding to
    # 2 dp it ties with 0.3, so the name tie-break picks Bills.
    user_id = make_user()
    add_expense(user_id, 0.1, category="Food")
    add_expense(user_id, 0.2, category="Food")
    add_expense(user_id, 0.3, category="Bills")
    assert get_expense_stats(user_id)["top_category"] == "Bills"


def test_user_isolation(demo_id, make_user, add_expense):
    before = get_expense_stats(demo_id)
    other_id = make_user()
    add_expense(other_id, 1000, category="Shopping")
    assert get_expense_stats(demo_id) == before
    assert get_expense_stats(other_id) == {
        "total_spent": 1000.0,
        "transaction_count": 1,
        "top_category": "Shopping",
    }
