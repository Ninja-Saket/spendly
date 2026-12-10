import html
import inspect
import os
import re

import pytest

import app as spendly_app
from database.db import get_user_by_email

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_PATH = os.path.join(PROJECT_ROOT, "templates", "analytics.html")
CSS_PATH = os.path.join(PROJECT_ROOT, "static", "css", "analytics.css")
HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
NAV_LINK_RE = re.compile(r'<a\b[^>]*href="/analytics"[^>]*>(.*?)</a>', re.S)


@pytest.fixture
def signed_in(client, seeded_db):
    """Put the seeded demo user in the session directly."""
    demo = get_user_by_email("demo@spendly.com")
    with client.session_transaction() as sess:
        sess["user_id"] = demo["id"]
        sess["user_name"] = demo["name"]
    return client


def _get(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"
    return html.unescape(resp.get_data(as_text=True))


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ #
# Route / access control                                              #
# ------------------------------------------------------------------ #

def test_analytics_signed_out_redirects_to_login(client, fresh_db):
    resp = client.get("/analytics")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_analytics_signed_out_follow_redirect_lands_on_login(client, fresh_db):
    resp = client.get("/analytics", follow_redirects=True)
    assert resp.status_code == 200
    assert resp.request.path == "/login"


def test_analytics_signed_in_renders_coming_soon_page(signed_in):
    body = _get(signed_in, "/analytics")
    assert "Analytics is coming soon" in body
    assert "What's coming" in body


def test_analytics_page_title(signed_in):
    body = _get(signed_in, "/analytics")
    assert "<title>Analytics — Spendly</title>" in re.sub(r"\s+", " ", body) \
        or "Analytics — Spendly" in body


def test_analytics_stale_session_redirects_and_clears_session(client, fresh_db):
    with client.session_transaction() as sess:
        sess["user_id"] = 999999
        sess["user_name"] = "Ghost"
    resp = client.get("/analytics")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess, "Stale session should be cleared"


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_analytics_rejects_non_get_methods(signed_in, method):
    resp = getattr(signed_in, method)("/analytics")
    assert resp.status_code == 405


def test_analytics_url_for_endpoint_resolves(app):
    with app.test_request_context():
        from flask import url_for
        assert url_for("analytics") == "/analytics"


# ------------------------------------------------------------------ #
# Navbar                                                              #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("path", ["/", "/login"])
def test_signed_out_pages_have_no_analytics_nav_link(client, fresh_db, path):
    body = _get(client, path)
    assert 'class="nav-analytics"' not in body
    assert 'href="/analytics"' not in body


@pytest.mark.parametrize("path", ["/profile", "/analytics"])
def test_signed_in_navbar_has_analytics_link(signed_in, path):
    body = _get(signed_in, path)
    matches = [m for m in NAV_LINK_RE.finditer(body)
               if "nav-analytics" in m.group(0)]
    assert matches, f"Expected nav-analytics link to /analytics on {path}"
    assert "Analytics" in matches[0].group(1)


def test_analytics_link_is_active_on_analytics_page(signed_in):
    body = _get(signed_in, "/analytics")
    assert body.count('aria-current="page"') == 1
    link = next(m.group(0) for m in NAV_LINK_RE.finditer(body)
                if "nav-analytics" in m.group(0))
    assert 'aria-current="page"' in link


def test_analytics_link_not_active_on_profile_page(signed_in):
    body = _get(signed_in, "/profile")
    assert 'aria-current="page"' not in body


def test_existing_navbar_items_still_present_on_analytics(signed_in):
    body = _get(signed_in, "/analytics")
    demo = get_user_by_email("demo@spendly.com")
    assert "nav-user" in body
    assert demo["name"] in body
    assert "Sign out" in body


# ------------------------------------------------------------------ #
# Page content                                                        #
# ------------------------------------------------------------------ #

def test_analytics_has_four_feature_preview_cards(signed_in):
    body = _get(signed_in, "/analytics")
    assert body.count('class="feature-preview ') == 4


@pytest.mark.parametrize("title", [
    "Monthly trends",
    "Category deep-dives",
    "Spending rhythm",
    "Export your data",
])
def test_analytics_feature_card_titles_present(signed_in, title):
    assert title in _get(signed_in, "/analytics")


def test_analytics_each_card_has_coming_soon_pill(signed_in):
    body = _get(signed_in, "/analytics")
    assert body.count('class="soon-pill"') == 4
    pills = re.findall(r'<[^>]*class="soon-pill"[^>]*>(.*?)</', body, re.S)
    assert len(pills) == 4
    assert all("Coming soon" in p for p in pills), pills


def test_analytics_back_to_profile_link(signed_in):
    body = _get(signed_in, "/analytics")
    m = re.search(r'<a\b[^>]*href="([^"]*)"[^>]*>[^<]*Back to your profile', body)
    assert m, "Expected a 'Back to your profile' link"
    assert m.group(1) == "/profile"


def test_analytics_sample_chart_labelled_illustrative(signed_in):
    body = _get(signed_in, "/analytics")
    m = re.search(r'aria-label="([^"]*not your data[^"]*)"', body)
    assert m, "Chart aria-label should say it is not your data"


def test_analytics_sample_chart_has_24_segments(signed_in):
    body = _get(signed_in, "/analytics")
    assert body.count('class="seg ') == 24


@pytest.mark.parametrize("month", ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
def test_analytics_sample_chart_month_labels(signed_in, month):
    assert month in _get(signed_in, "/analytics")


@pytest.mark.parametrize("leak", ["Groceries", "Electricity bill"])
def test_analytics_does_not_leak_seeded_expense_data(signed_in, leak):
    assert leak not in _get(signed_in, "/analytics")


# ------------------------------------------------------------------ #
# Static quality checks                                               #
# ------------------------------------------------------------------ #

def test_analytics_template_has_no_hex_colours():
    assert not HEX_RE.search(_read(TEMPLATE_PATH))


def test_analytics_template_has_no_inline_style_attribute():
    assert "style=" not in _read(TEMPLATE_PATH)


def test_analytics_template_has_no_style_tag():
    assert "<style" not in _read(TEMPLATE_PATH)


def test_analytics_template_has_no_hardcoded_internal_hrefs():
    assert 'href="/' not in _read(TEMPLATE_PATH)


def test_analytics_template_has_no_script_tag():
    assert "<script" not in _read(TEMPLATE_PATH)


def test_analytics_css_has_no_hex_colours():
    assert not HEX_RE.search(_read(CSS_PATH))


def test_analytics_css_respects_reduced_motion():
    assert "prefers-reduced-motion" in _read(CSS_PATH)


def test_analytics_css_defines_focus_visible():
    assert ":focus-visible" in _read(CSS_PATH)


def test_analytics_view_has_no_db_logic():
    source = inspect.getsource(spendly_app.analytics)
    assert "get_db" not in source
    assert "SELECT" not in source.upper()
