"""Step 5 — Category breakdown helper tests for the profile page."""

import pytest

from database.db import _largest_remainder_percents, get_category_breakdown


# --- _largest_remainder_percents (pure) ---


def test_lr_empty():
    assert _largest_remainder_percents([]) == []


def test_lr_single():
    assert _largest_remainder_percents([42.5]) == [100]


def test_lr_three_equal():
    assert _largest_remainder_percents([1, 1, 1]) == [34, 33, 33]


def test_lr_tie_goes_to_larger_total():
    # 7/15 = 46.67, 4/15 = 26.67 each: all remainders tie, so the larger
    # total wins first, then the earlier position.
    assert _largest_remainder_percents([7, 4, 4]) == [47, 27, 26]
    assert _largest_remainder_percents([4, 4, 7]) == [27, 26, 47]


def test_lr_seven_equal():
    assert _largest_remainder_percents([1] * 7) == [15, 15, 14, 14, 14, 14, 14]


def test_lr_old_profile_data_regression():
    totals = [5058.00, 4689.75, 3499.00, 1345.00, 1250.00, 1215.75, 780.00]
    assert _largest_remainder_percents(totals) == [28, 26, 20, 8, 7, 7, 4]


@pytest.mark.parametrize(
    "totals",
    [
        [99.99, 0.01],
        [120.0, 67.9, 60.25, 30.0, 15.99, 12.0, 9.75],
        [1, 1, 1],
        [1] * 7,
        [0.01] * 3,
        [1000000.0, 0.01, 0.01],
        [33.33, 33.33, 33.34],
        [5058.00, 4689.75, 3499.00, 1345.00, 1250.00, 1215.75, 780.00],
    ],
)
def test_lr_always_ints_summing_to_100(totals):
    percents = _largest_remainder_percents(totals)
    assert len(percents) == len(totals)
    assert all(type(p) is int for p in percents)
    assert sum(percents) == 100


def test_lr_zero_total_still_sums_to_100():
    assert _largest_remainder_percents([0, 0]) == [50, 50]


# --- get_category_breakdown (DB) ---


def test_seeded_breakdown_exact(demo_id):
    assert get_category_breakdown(demo_id) == [
        {"category": "Bills", "total": 120.0, "percent": 38},
        {"category": "Food", "total": 67.9, "percent": 21},
        {"category": "Shopping", "total": 60.25, "percent": 19},
        {"category": "Health", "total": 30.0, "percent": 10},
        {"category": "Entertainment", "total": 15.99, "percent": 5},
        {"category": "Transport", "total": 12.0, "percent": 4},
        {"category": "Other", "total": 9.75, "percent": 3},
    ]


def test_rows_are_dicts_with_contract_keys_and_types(demo_id):
    rows = get_category_breakdown(demo_id)
    assert rows
    for row in rows:
        assert type(row) is dict
        assert set(row) == {"category", "total", "percent"}
        assert isinstance(row["category"], str)
        assert type(row["total"]) is float
        assert type(row["percent"]) is int


def test_one_entry_per_category(demo_id):
    rows = get_category_breakdown(demo_id)
    categories = [row["category"] for row in rows]
    assert len(rows) == 7
    assert len(set(categories)) == 7


def test_sorted_total_desc_then_name(make_user, add_expense):
    user_id = make_user()
    add_expense(user_id, 50, "Food")
    add_expense(user_id, 50, "Bills")
    add_expense(user_id, 10, "Health")
    rows = get_category_breakdown(user_id)
    assert [row["category"] for row in rows] == ["Bills", "Food", "Health"]


def test_percents_match_helper(demo_id):
    rows = get_category_breakdown(demo_id)
    percents = [row["percent"] for row in rows]
    assert percents == _largest_remainder_percents([row["total"] for row in rows])
    assert sum(percents) == 100


def test_totals_rounded_2dp(make_user, add_expense):
    user_id = make_user()
    add_expense(user_id, 0.1, "Food")
    add_expense(user_id, 0.2, "Food")
    assert get_category_breakdown(user_id) == [
        {"category": "Food", "total": 0.3, "percent": 100}
    ]


def test_user_isolation(demo_id, make_user, add_expense):
    before = get_category_breakdown(demo_id)
    other_id = make_user()
    add_expense(other_id, 5000, "Other")
    assert get_category_breakdown(demo_id) == before
    assert get_category_breakdown(other_id) == [
        {"category": "Other", "total": 5000.0, "percent": 100}
    ]


def test_empty_user_and_unknown_user(make_user):
    assert get_category_breakdown(make_user()) == []
    assert get_category_breakdown(999999) == []
