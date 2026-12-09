import math
import os
import re
from collections import defaultdict
from datetime import date

import pytest

import app as spendly_app
from app import (
    PROFILE_CATEGORY_BREAKDOWN,
    PROFILE_STATS,
    PROFILE_TRANSACTIONS,
    PROFILE_USER,
)
from database.db import CATEGORIES

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_PATH = os.path.join(PROJECT_ROOT, "templates", "profile.html")
CSS_PATH = os.path.join(PROJECT_ROOT, "static", "css", "profile.css")
HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")


@pytest.fixture
def signed_in(client):
    """Put a user in the session directly; /profile does not touch the DB."""
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["user_name"] = "Demo User"
    return client


def _body(client):
    resp = client.get("/profile")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _text(body):
    return re.sub(r"<[^>]+>", "", body)


def _largest_remainder(totals):
    grand = sum(totals)
    shares = [t * 100 / grand for t in totals]
    floors = [math.floor(s) for s in shares]
    leftover = 100 - sum(floors)
    order = sorted(
        range(len(shares)), key=lambda i: shares[i] - floors[i], reverse=True
    )
    for i in order[:leftover]:
        floors[i] += 1
    return floors


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_profile_requires_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")

    resp = client.get("/profile", follow_redirects=True)
    assert resp.request.path == "/login"


def test_profile_redirects_again_after_logout(signed_in):
    assert signed_in.get("/profile").status_code == 200
    signed_in.get("/logout")
    resp = signed_in.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_signed_in_loads_page_assets(signed_in):
    body = _body(signed_in)
    assert "css/profile.css" in body
    assert "family=DM+Mono" in body


# ------------------------------------------------------------------ #
# Sections                                                            #
# ------------------------------------------------------------------ #

def test_identity_band(signed_in):
    body = _body(signed_in)
    assert PROFILE_USER["name"] in body
    assert PROFILE_USER["email"] in body
    assert "Member since March 2026" in body
    assert ">DU</span>" in body


def test_summary_stats(signed_in):
    body = _body(signed_in)
    assert "Total spent" in body
    assert "₹17,837.50" in body
    assert "Expenses" in body
    assert ">12</dd>" in body
    assert "Top category" in body
    assert "Bills" in body
    assert "20 Nov 2026 – 07 Dec 2026" in body


def test_transaction_table(signed_in):
    body = _body(signed_in)
    assert body.count('class="txn-row"') == len(PROFILE_TRANSACTIONS)

    positions = [body.index(t["description"]) for t in PROFILE_TRANSACTIONS]
    assert positions == sorted(positions)

    assert "₹2,340.50" in body
    assert "₹489.25" in body
    assert "07 Dec 2026" in body
    assert 'datetime="2026-12-07"' in body


def test_table_category_badges_use_css_classes(signed_in):
    body = _body(signed_in)
    for t in PROFILE_TRANSACTIONS:
        assert f'class="cat-badge cat-{t["category"].lower()}"' in body


def test_category_breakdown_legend(signed_in):
    body = _body(signed_in)
    assert "Breakdown by category" in body
    assert body.count('class="legend-item') == len(PROFILE_CATEGORY_BREAKDOWN)
    assert "₹5,058.00" in body
    assert "28%" in body


# ------------------------------------------------------------------ #
# The ₹100 grid                                                       #
# ------------------------------------------------------------------ #

def test_grid_has_one_square_per_percent_in_order(signed_in):
    body = _body(signed_in)
    cells = re.findall(r'class="spend-cell (cat-[a-z]+)"', body)
    assert len(cells) == 100

    expected = []
    for row in PROFILE_CATEGORY_BREAKDOWN:
        expected += [f"cat-{row['category'].lower()}"] * row["percent"]
    assert cells == expected


def test_grid_statement(signed_in):
    text = _text(_body(signed_in))
    assert "Of every ₹100 you spent, ₹28 went to Bills." in text
    assert "Each square is ₹1 of every ₹100." in text


def test_grid_is_accessible_image(signed_in):
    body = _body(signed_in)
    assert 'role="img"' in body
    match = re.search(r'class="spend-grid" role="img" aria-label="([^"]+)"', body)
    assert match
    assert "Bills 28" in match.group(1)


# ------------------------------------------------------------------ #
# Spec / CLAUDE.md rules                                              #
# ------------------------------------------------------------------ #

def test_template_has_no_hex_inline_styles_or_hardcoded_links():
    source = _read(TEMPLATE_PATH)
    assert not HEX_RE.search(source)
    assert "style=" not in source
    assert "<style" not in source
    assert 'href="/' not in source


def test_css_has_no_hex_and_meets_quality_floor():
    css = _read(CSS_PATH)
    assert not HEX_RE.search(css)
    assert "prefers-reduced-motion" in css
    assert ":focus-visible" in css


def test_navbar_shows_signed_in_state(client, seeded_db):
    client.post(
        "/login", data={"email": "demo@spendly.com", "password": "demo123"}
    )
    body = _body(client)
    assert "nav-user" in body
    assert "Demo User" in body
    assert "Sign out" in body
    assert "Sign in" not in body


# ------------------------------------------------------------------ #
# Hardcoded data consistency (rules Step 5 must keep)                 #
# ------------------------------------------------------------------ #

def test_transactions_match_stats():
    total = round(sum(t["amount"] for t in PROFILE_TRANSACTIONS), 2)
    assert total == PROFILE_STATS["total_spent"]
    assert len(PROFILE_TRANSACTIONS) == PROFILE_STATS["transaction_count"]


def test_breakdown_totals_match_transactions():
    by_category = defaultdict(float)
    for t in PROFILE_TRANSACTIONS:
        by_category[t["category"]] += t["amount"]
    assert len(PROFILE_CATEGORY_BREAKDOWN) == len(by_category)
    for row in PROFILE_CATEGORY_BREAKDOWN:
        assert round(by_category[row["category"]], 2) == row["total"]


def test_breakdown_sorted_largest_first():
    totals = [row["total"] for row in PROFILE_CATEGORY_BREAKDOWN]
    assert totals == sorted(totals, reverse=True)


def test_breakdown_percents_are_ints_summing_to_100():
    percents = [row["percent"] for row in PROFILE_CATEGORY_BREAKDOWN]
    assert all(isinstance(p, int) for p in percents)
    assert sum(percents) == 100
    totals = [row["total"] for row in PROFILE_CATEGORY_BREAKDOWN]
    assert percents == _largest_remainder(totals)


def test_top_category_is_first_in_breakdown():
    assert PROFILE_STATS["top_category"] == PROFILE_CATEGORY_BREAKDOWN[0]["category"]


def test_all_categories_are_known():
    for t in PROFILE_TRANSACTIONS:
        assert t["category"] in CATEGORIES
    for row in PROFILE_CATEGORY_BREAKDOWN:
        assert row["category"] in CATEGORIES


def test_transaction_dates_are_iso_newest_first():
    dates = [date.fromisoformat(t["date"]) for t in PROFILE_TRANSACTIONS]
    assert dates == sorted(dates, reverse=True)


# ------------------------------------------------------------------ #
# Filters + empty state                                               #
# ------------------------------------------------------------------ #

def test_inr_filter_uses_indian_grouping(app):
    inr = app.jinja_env.filters["inr"]
    assert inr(17837.5) == "₹17,837.50"
    assert inr(123456.7) == "₹1,23,456.70"
    assert inr(12345678) == "₹1,23,45,678.00"
    assert inr(999) == "₹999.00"
    assert inr(0) == "₹0.00"
    assert inr(None) == "₹0.00"


def test_short_date_and_initials_filters(app):
    short_date = app.jinja_env.filters["short_date"]
    initials = app.jinja_env.filters["initials"]
    assert short_date("2026-12-07") == "07 Dec 2026"
    assert short_date(date(2026, 3, 1)) == "01 Mar 2026"
    assert short_date("") == ""
    assert initials("Demo User") == "DU"
    assert initials("Mary Jane Watson") == "MW"
    assert initials("alice") == "A"
    assert initials("   ") == ""


def test_empty_state(signed_in, monkeypatch):
    monkeypatch.setattr(spendly_app, "PROFILE_TRANSACTIONS", [])
    monkeypatch.setattr(spendly_app, "PROFILE_CATEGORY_BREAKDOWN", [])
    body = _body(signed_in)
    assert "No expenses yet" in body
    assert 'href="/expenses/add"' in body
    assert body.count('class="spend-cell is-empty"') == 100
    assert "txn-table" not in body
