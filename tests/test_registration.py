import sys

import pytest
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, init_db, seed_db

REQUIRED_MSG = "All fields are required."
EMAIL_MSG = "Please enter a valid email address."
PASSWORD_MSG = "Password must be at least 8 characters."
DUPLICATE_MSG = "An account with this email already exists."
SUCCESS_MSG = "Account created — please sign in."

VALID = {"name": "Alice", "email": "alice@example.com", "password": "secret123"}


@pytest.fixture
def fresh_db(app, db_path):
    # `app` first: importing app.py seeds the session DB before db_path
    # redirects DB_PATH to a fresh file for this test.
    init_db()
    return db_path


@pytest.fixture
def seeded_db(fresh_db):
    seed_db()
    return fresh_db


def _post(client, **overrides):
    data = {**VALID, **overrides}
    return client.post("/register", data=data)


def _users_with_email(email):
    conn = get_db()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM users WHERE email = ?", (email,)
        ).fetchone()[0]
    finally:
        conn.close()


def _user_count():
    conn = get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


def test_register_get_renders_form(client, fresh_db):
    resp = client.get("/register")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'action="/register"' in body
    assert 'minlength="8"' in body


def test_register_success_redirects_to_login(client, fresh_db):
    resp = _post(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_register_success_stores_normalised_user(client, fresh_db):
    _post(client, name="  Alice ", email="  Alice@Example.COM ")
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, password_hash FROM users WHERE email = ?",
            ("alice@example.com",),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["name"] == "Alice"
    assert row["email"] == "alice@example.com"
    assert row["password_hash"] != VALID["password"]
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))
    assert check_password_hash(row["password_hash"], VALID["password"])


def test_register_success_flashes_on_login_page(client, fresh_db):
    resp = client.post("/register", data=VALID, follow_redirects=True)
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert resp.request.path == "/login"
    assert SUCCESS_MSG in body
    assert "auth-success" in body


def test_register_duplicate_email_rejected_any_case(client, fresh_db):
    _post(client, email="bob@example.com")
    resp = _post(client, email="BOB@Example.com")
    assert resp.status_code == 400
    assert DUPLICATE_MSG in resp.get_data(as_text=True)
    assert _users_with_email("bob@example.com") == 1


def test_register_seeded_demo_email_rejected(client, seeded_db):
    resp = _post(client, email="demo@spendly.com")
    assert resp.status_code == 400
    assert DUPLICATE_MSG in resp.get_data(as_text=True)
    assert _users_with_email("demo@spendly.com") == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"email": ""},
        {"password": ""},
        {"name": "   "},
        {"email": "   "},
        {"password": "         "},
    ],
)
def test_register_missing_fields_rejected(client, fresh_db, overrides):
    resp = _post(client, **overrides)
    assert resp.status_code == 400
    assert REQUIRED_MSG in resp.get_data(as_text=True)
    assert _user_count() == 0


@pytest.mark.parametrize("missing_key", ["name", "email", "password"])
def test_register_absent_form_key_rejected(client, fresh_db, missing_key):
    data = {k: v for k, v in VALID.items() if k != missing_key}
    resp = client.post("/register", data=data)
    assert resp.status_code == 400
    assert REQUIRED_MSG in resp.get_data(as_text=True)
    assert _user_count() == 0


@pytest.mark.parametrize(
    "email", ["notanemail", "a@@b.com", "@b.com", "a@", "a@bcom"]
)
def test_register_invalid_email_rejected(client, fresh_db, email):
    resp = _post(client, email=email)
    assert resp.status_code == 400
    assert EMAIL_MSG in resp.get_data(as_text=True)
    assert _user_count() == 0


def test_register_short_password_rejected(client, fresh_db):
    resp = _post(client, password="1234567")
    assert resp.status_code == 400
    assert PASSWORD_MSG in resp.get_data(as_text=True)
    assert _user_count() == 0


def test_register_password_min_length_accepted(client, fresh_db):
    resp = _post(client, password="12345678")
    assert resp.status_code == 302
    assert _users_with_email(VALID["email"]) == 1


def test_register_failed_submit_keeps_name_and_email(client, fresh_db):
    resp = _post(client, email="  Alice@Example.com ", password="short-7")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 400
    assert 'value="Alice"' in body
    assert 'value="alice@example.com"' in body
    assert "short-7" not in body


def test_register_validation_order(client, fresh_db):
    resp = _post(client, name="", email="notanemail")
    assert REQUIRED_MSG in resp.get_data(as_text=True)

    resp = _post(client, email="notanemail", password="short")
    body = resp.get_data(as_text=True)
    assert EMAIL_MSG in body
    assert PASSWORD_MSG not in body


def test_register_integrity_error_shows_duplicate_message(
    client, fresh_db, monkeypatch
):
    create_user("Existing", VALID["email"], "whatever123")
    # Simulate a race: the pre-check misses, the INSERT hits the UNIQUE constraint.
    monkeypatch.setattr(sys.modules["app"], "get_user_by_email", lambda e: None)
    resp = _post(client)
    assert resp.status_code == 400
    assert DUPLICATE_MSG in resp.get_data(as_text=True)
    assert _users_with_email(VALID["email"]) == 1


def test_register_does_not_log_user_in(client, fresh_db):
    _post(client)
    with client.session_transaction() as sess:
        assert set(sess.keys()) <= {"_flashes"}
