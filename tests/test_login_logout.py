import pytest

from database.db import create_user, get_user_by_email

REQUIRED_MSG = "Email and password are required."
INVALID_MSG = "Invalid email or password."
LOGOUT_MSG = "You have been signed out."

USER = {"name": "Alice", "email": "alice@example.com", "password": "secret123"}


@pytest.fixture
def alice(fresh_db):
    """Create Alice in the fresh DB and return her user id."""
    return create_user(**USER)


def _login(client, email=USER["email"], password=USER["password"], **kwargs):
    return client.post(
        "/login", data={"email": email, "password": password}, **kwargs
    )


def _session_keys(client):
    with client.session_transaction() as sess:
        return set(sess.keys())


# ------------------------------------------------------------------ #
# GET /login                                                          #
# ------------------------------------------------------------------ #

def test_login_get_renders_form(client, fresh_db):
    resp = client.get("/login")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'action="/login"' in body
    assert 'value=""' in body


def test_login_get_when_signed_in_redirects_to_profile(client, alice):
    _login(client)
    resp = client.get("/login")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_register_get_when_signed_in_redirects_to_profile(client, alice):
    _login(client)
    resp = client.get("/register")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_register_post_when_signed_in_creates_no_user(client, alice):
    _login(client)
    resp = client.post(
        "/register",
        data={"name": "Bob", "email": "bob@example.com", "password": "secret123"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert get_user_by_email("bob@example.com") is None


def test_register_accessible_again_after_logout(client, alice):
    _login(client)
    client.get("/logout")
    assert client.get("/register").status_code == 200


# ------------------------------------------------------------------ #
# Successful login                                                    #
# ------------------------------------------------------------------ #

def test_login_demo_user_redirects_to_profile(client, seeded_db):
    # demo123 is 7 chars: login must not apply the registration length rule.
    resp = _login(client, "demo@spendly.com", "demo123")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_login_sets_only_user_id_and_name(client, alice):
    _login(client)
    with client.session_transaction() as sess:
        assert set(sess.keys()) == {"user_id", "user_name"}
        assert sess["user_id"] == alice
        assert sess["user_name"] == "Alice"


def test_login_clears_previous_session(client, alice):
    with client.session_transaction() as sess:
        sess["stale"] = 1
    _login(client)
    assert "stale" not in _session_keys(client)


def test_login_cookie_flags(client, alice):
    resp = _login(client)
    cookie = " ".join(resp.headers.getlist("Set-Cookie"))
    assert "SameSite=Lax" in cookie
    assert "HttpOnly" in cookie


@pytest.mark.parametrize("email", ["  Alice@Example.COM ", "ALICE@EXAMPLE.COM"])
def test_login_email_is_normalised(client, alice, email):
    resp = _login(client, email=email)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_registered_user_can_log_in(client, fresh_db):
    reg = client.post("/register", data=USER)
    assert reg.status_code == 302
    resp = _login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


# ------------------------------------------------------------------ #
# Failed login                                                        #
# ------------------------------------------------------------------ #

def test_login_wrong_password(client, alice):
    resp = _login(client, password="wrong-pass-1")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 401
    assert INVALID_MSG in body
    assert 'value="alice@example.com"' in body
    assert "wrong-pass-1" not in body
    assert "user_id" not in _session_keys(client)


def test_login_unknown_email(client, fresh_db):
    resp = _login(client, email="nobody@example.com")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 401
    assert INVALID_MSG in body
    assert REQUIRED_MSG not in body


@pytest.mark.parametrize("password", ["SECRET123", " secret123 "])
def test_login_password_not_normalised(client, alice, password):
    resp = _login(client, password=password)
    assert resp.status_code == 401
    assert INVALID_MSG in resp.get_data(as_text=True)


@pytest.mark.parametrize(
    "email, password",
    [("", "secret123"), ("alice@example.com", ""), ("", ""), ("   ", "secret123")],
)
def test_login_missing_fields(client, fresh_db, email, password):
    resp = _login(client, email=email, password=password)
    assert resp.status_code == 400
    assert REQUIRED_MSG in resp.get_data(as_text=True)
    assert "user_id" not in _session_keys(client)


@pytest.mark.parametrize(
    "data", [{"password": "secret123"}, {"email": "alice@example.com"}, {}]
)
def test_login_absent_form_keys(client, fresh_db, data):
    resp = client.post("/login", data=data)
    assert resp.status_code == 400
    assert REQUIRED_MSG in resp.get_data(as_text=True)


def test_login_required_check_runs_before_authentication(client, fresh_db):
    resp = _login(client, email="nobody@example.com", password="")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 400
    assert REQUIRED_MSG in body
    assert INVALID_MSG not in body


# ------------------------------------------------------------------ #
# Navbar                                                              #
# ------------------------------------------------------------------ #

def test_navbar_when_signed_out(client, fresh_db):
    body = client.get("/").get_data(as_text=True)
    assert "Sign in" in body
    assert "Get started" in body
    assert "Sign out" not in body
    assert "nav-user" not in body


def test_navbar_when_signed_in(client, alice):
    _login(client)
    body = client.get("/").get_data(as_text=True)
    assert "nav-user" in body
    assert "Alice" in body
    assert "Sign out" in body
    assert "Sign in" not in body
    assert "Get started" not in body


def test_navbar_escapes_user_name(client, fresh_db):
    create_user("<b>x</b>", "xss@example.com", "secret123")
    _login(client, email="xss@example.com")
    body = client.get("/").get_data(as_text=True)
    assert "&lt;b&gt;x&lt;/b&gt;" in body
    assert "<b>x</b>" not in body


# ------------------------------------------------------------------ #
# Logout                                                              #
# ------------------------------------------------------------------ #

def test_logout_redirects_to_login(client, alice):
    _login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_logout_clears_session_and_flashes(client, alice):
    _login(client)
    resp = client.get("/logout", follow_redirects=True)
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert resp.request.path == "/login"
    assert LOGOUT_MSG in body
    assert "auth-success" in body

    keys = _session_keys(client)
    assert "user_id" not in keys
    assert "user_name" not in keys

    nav = client.get("/").get_data(as_text=True)
    assert "Sign in" in nav
    assert "Get started" in nav
    assert "Sign out" not in nav


def test_logout_clears_whole_session(client, alice):
    _login(client)
    with client.session_transaction() as sess:
        sess["extra"] = "x"
    client.get("/logout")
    assert _session_keys(client) <= {"_flashes"}


def test_logout_when_signed_out(client, fresh_db):
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    followed = client.get("/logout", follow_redirects=True)
    assert followed.status_code == 200
    assert followed.request.path == "/login"
