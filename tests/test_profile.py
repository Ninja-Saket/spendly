import inspect
import os
import re
from collections import defaultdict
from datetime import date, datetime

import pytest

import app as spendly_app
from app import _member_since
from database.db import (
    CATEGORIES,
    SEED_EXPENSES,
    create_user,
    get_category_breakdown,
    get_db,
    get_expense_stats,
    get_user_by_email,
    get_user_expenses,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_PATH = os.path.join(PROJECT_ROOT, "templates", "profile.html")
CSS_PATH = os.path.join(PROJECT_ROOT, "static", "css", "profile.css")
HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")

TODAY = date.today()
# Seed rows are (day of current month, amount, category, description).
NEWEST_FIRST = sorted(SEED_EXPENSES, key=lambda e: e[0], reverse=True)
EXPECTED_BREAKDOWN = [
    ("Bills", 38),
    ("Food", 21),
    ("Shopping", 19),
    ("Health", 10),
    ("Entertainment", 5),
    ("Transport", 4),
    ("Other", 3),
]


@pytest.fixture
def signed_in(client, seeded_db):
    """Put the seeded demo user in the session directly."""
    demo = get_user_by_email("demo@spendly.com")
    with client.session_transaction() as sess:
        sess["user_id"] = demo["id"]
        sess["user_name"] = demo["name"]
    return client


def _body(client):
    resp = client.get("/profile")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _text(body):
    return re.sub(r"<[^>]+>", "", body)


def _fmt(d):
    return d.strftime("%d %b %Y")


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


def test_stale_session_redirects_and_clears(client, fresh_db):
    user_id = create_user("Gone Soon", "gone@example.com", "secret123")
    client.post("/login", data={"email": "gone@example.com", "password": "secret123"})
    conn = get_db()
    try:
        with conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    finally:
        conn.close()

    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_unknown_user_id_in_session_redirects(client, fresh_db):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
        sess["user_name"] = "Ghost"
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


# ------------------------------------------------------------------ #
# Sections                                                            #
# ------------------------------------------------------------------ #

def test_identity_band(signed_in):
    body = _body(signed_in)
    demo = get_user_by_email("demo@spendly.com")
    # created_at is UTC; derive the month from the DB, not from today.
    expected = datetime.fromisoformat(demo["created_at"]).strftime("%B %Y")
    assert "Demo User" in body
    assert "demo@spendly.com" in body
    assert f"Member since {expected}" in body
    assert ">DU</span>" in body


def test_summary_stats(signed_in):
    body = _body(signed_in)
    assert "Total spent" in body
    assert "₹315.89" in body
    assert "Expenses" in body
    assert ">8</dd>" in body
    assert "Top category" in body
    assert 'class="ledger-item cat-bills"' in body
    oldest, newest = TODAY.replace(day=1), TODAY.replace(day=25)
    assert f"{_fmt(oldest)} – {_fmt(newest)}" in body


def test_transaction_table(signed_in):
    body = _body(signed_in)
    assert body.count('class="txn-row"') == len(SEED_EXPENSES)

    descriptions = re.findall(r'<td class="txn-desc">([^<]*)</td>', body)
    assert descriptions == [e[3] for e in NEWEST_FIRST]

    assert "₹45.50" in body
    assert "₹120.00" in body
    assert "₹22.40" in body
    assert f'datetime="{TODAY.replace(day=25).isoformat()}"' in body


def test_table_category_badges_use_css_classes(signed_in):
    body = _body(signed_in)
    for _, _, category, _ in SEED_EXPENSES:
        assert f'class="cat-badge cat-{category.lower()}"' in body


def test_category_breakdown_legend(signed_in):
    body = _body(signed_in)
    assert "Breakdown by category" in body
    assert body.count('class="legend-item') == len(EXPECTED_BREAKDOWN)
    assert "₹120.00" in body
    assert "38%" in body
    percents = [int(p) for p in re.findall(r'legend-percent mono">(\d+)%', body)]
    assert sum(percents) == 100


# ------------------------------------------------------------------ #
# The ₹100 grid                                                       #
# ------------------------------------------------------------------ #

def test_grid_has_one_square_per_percent_in_order(signed_in):
    body = _body(signed_in)
    cells = re.findall(r'class="spend-cell (cat-[a-z]+)"', body)
    assert len(cells) == 100

    expected = []
    for category, percent in EXPECTED_BREAKDOWN:
        expected += [f"cat-{category.lower()}"] * percent
    assert cells == expected


def test_grid_statement(signed_in):
    text = _text(_body(signed_in))
    assert "Of every ₹100 you spent, ₹38 went to Bills." in text
    assert "Each square is ₹1 of every ₹100." in text


def test_grid_is_accessible_image(signed_in):
    body = _body(signed_in)
    assert 'role="img"' in body
    match = re.search(r'class="spend-grid" role="img" aria-label="([^"]+)"', body)
    assert match
    assert "Bills 38" in match.group(1)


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


def test_profile_route_has_no_sql_or_hardcoded_data():
    route_source = inspect.getsource(spendly_app.profile)
    assert "get_db" not in route_source
    assert "SELECT" not in route_source
    # Split string keeps this file clean for the spec DoD grep check.
    assert "PROFILE" + "_" not in inspect.getsource(spendly_app)


# ------------------------------------------------------------------ #
# Cross-helper consistency                                            #
# ------------------------------------------------------------------ #

def test_transactions_match_stats(demo_id):
    expenses = get_user_expenses(demo_id)
    stats = get_expense_stats(demo_id)
    assert round(sum(e["amount"] for e in expenses), 2) == stats["total_spent"]
    assert len(expenses) == stats["transaction_count"]


def test_breakdown_totals_match_transactions(demo_id):
    by_category = defaultdict(float)
    for e in get_user_expenses(demo_id):
        by_category[e["category"]] += e["amount"]
    breakdown = get_category_breakdown(demo_id)
    assert len(breakdown) == len(by_category)
    for row in breakdown:
        assert round(by_category[row["category"]], 2) == row["total"]


def test_top_category_is_first_in_breakdown(demo_id):
    stats = get_expense_stats(demo_id)
    assert stats["top_category"] == get_category_breakdown(demo_id)[0]["category"]


def test_all_categories_are_known(demo_id):
    for e in get_user_expenses(demo_id):
        assert e["category"] in CATEGORIES
    for row in get_category_breakdown(demo_id):
        assert row["category"] in CATEGORIES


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


def test_member_since_format():
    assert _member_since("2026-12-09 10:11:12") == "December 2026"
    assert _member_since("2026-03-01 00:00:00") == "March 2026"
    assert _member_since(None) == ""
    assert _member_since("") == ""


def test_empty_state(client, seeded_db):
    create_user("Nina New", "nina@example.com", "secret123")
    client.post("/login", data={"email": "nina@example.com", "password": "secret123"})
    body = _body(client)

    assert "Nina New" in body
    assert "nina@example.com" in body
    assert ">NN</span>" in body
    assert ">0</dd>" in body
    assert "₹0.00" in body
    assert 'class="ledger-item cat-other"' in body
    assert "—" in body
    assert "No expenses yet" in body
    assert 'href="/expenses/add"' in body
    assert body.count('class="spend-cell is-empty"') == 100

    assert "txn-table" not in body
    assert "ledger-period" not in body
    assert "demo@spendly.com" not in body
    assert "Demo User" not in body
    assert "Groceries" not in body
