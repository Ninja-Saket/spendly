# Spec: Login and Logout

## Overview
Let registered users sign in and out. Right now `GET /login` only renders `login.html`. Its form posts to a hardcoded `/login` URL that does not accept POST, and `/logout` is a stub that returns a plain string. This step does four things:
- Adds a `POST /login` handler. It checks the email and password against the `users` table with werkzeug's `check_password_hash`.
- On success, stores the user's id and name in Flask's signed session cookie.
- Replaces the `/logout` stub with a handler that clears the session.
- Makes the navbar switch between "Sign in / Get started" and "Sign out" depending on whether someone is signed in.

Registration (Step 2) creates real accounts. Every later step (profile, add/edit/delete expenses) needs to know who the current user is, so this step comes next.

## Depends on
- **Step 1, Database setup:** the `users` table, `get_db()`, and the seeded `demo@spendly.com` / `demo123` user.
- **Step 2, Registration:** `get_user_by_email()` in `database/db.py`, `app.secret_key`, and the flash-message display already in `login.html`.

## Routes
- `GET /login`: renders the sign-in form (already exists). If the user is already signed in, it redirects to `url_for('profile')` instead. Public.
- `POST /login`: validates the credentials. On success it starts a session and redirects to `url_for('profile')`. On failure it re-renders `login.html` with an error and the email the user entered. Public.
- `GET /logout`: clears the session, flashes "You have been signed out." (category `success`) and redirects to `url_for('login')`. If nobody is signed in, it still redirects to login without an error. Public; it is safe to call while signed out.

- `GET, POST /register` (existing, Step 2): if the user is already signed in, both methods redirect to `url_for('profile')` without rendering the form or creating a user.

`GET` and `POST /login` are both handled by the existing `login()` view (`methods=["GET", "POST"]`). Do not add a separate view function. Keep `/logout` as GET, to match the route table in CLAUDE.md.

## Database changes
No database changes. The `users` table already has `id`, `name`, `email` and `password_hash`.

New helper in `database/db.py` (a helper only, no schema change):
- `authenticate_user(email, password)`: looks up the user with `get_user_by_email(email)`. If the user exists and `check_password_hash(row["password_hash"], password)` is true, it returns the `sqlite3.Row`. Otherwise it returns `None`. The caller normalises the email first.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html`
    - Change `action="/login"` to `action="{{ url_for('login') }}"`. The hardcoded URL breaks CLAUDE.md.
    - Fill the email input back in after a failed submit with `value="{{ email or '' }}"`. Never fill in the password.
  - `templates/base.html`
    - In `.nav-links`, check `session.get('user_id')`. When it is set, show the user's name (`session.get('user_name')`) and a "Sign out" link to `url_for('logout')`. When it is not set, show the existing "Sign in" and "Get started" links.

## Files to change
- `app.py`
  - Import `session` from flask and `authenticate_user` from `database.db`.
  - Set `SESSION_COOKIE_SAMESITE="Lax"` in `app.config`. `HTTPONLY` is already on by default.
  - Change `login()` to accept GET and POST, as described under Routes.
  - Replace the `logout()` stub with the real handler.
- `database/db.py`: import `check_password_hash` and add `authenticate_user()`.
- `templates/login.html`: see Templates.
- `templates/base.html`: see Templates.
- `static/css/style.css`: style for the signed-in user's name in the navbar (for example `.nav-user`), using only existing CSS variables (for example `--ink-muted`).
- `CLAUDE.md`: update the route table so `GET, POST /login` and `GET /logout` read as implemented (Step 3).

## Files to create
- `tests/test_login_logout.py`: route tests that use the existing `app` and `db_path` fixtures in `tests/conftest.py`. Create users through `create_user()`, not through raw SQL.

## New dependencies
No new dependencies. `flask` and `werkzeug` are already in `requirements.txt`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders), never f-strings or `%` in SQL
- Passwords hashed with werkzeug; check them only with `check_password_hash`, and never compare or log plaintext
- Use CSS variables; never hardcode hex values
- All templates extend `base.html`
- All DB access lives in `database/db.py`. `login()` must not call `get_db()` or run SQL directly.
- Use `url_for()` for every internal link and redirect; no hardcoded paths
- Normalise input: `email.strip().lower()`. Do not strip the password.
- Do **not** apply the registration rules (email format, 8-character minimum) at login. The seeded `demo123` password is only 7 characters and must still work.
- Validation order. The first failure is the error shown:
  1. Email or password empty: "Email and password are required." (HTTP **400**)
  2. `authenticate_user()` returns `None`: "Invalid email or password." (HTTP **401**). Use the same message for an unknown email and a wrong password, so the form never reveals which emails are registered.
- On success, call `session.clear()` first so no data from an earlier session survives. Then set `session["user_id"] = user["id"]` and `session["user_name"] = user["name"]`, and respond with a **302** redirect to `url_for('profile')`. `/profile` is still the Step 4 stub, and that is expected.
- Logout calls `session.clear()`. It must not remove only `user_id`.
- Store nothing in the session except `user_id` and `user_name`, and never the password hash.
- Do not add a `login_required` decorator or protect any routes yet. That belongs to Step 4 and later.
- Do not touch the other stub routes (`/profile`, `/expenses/...`).

## Definition of done
- [ ] `python app.py` starts on port 5001 without errors
- [ ] In the page source of `/login`, the form action is generated by `url_for` and renders as `/login`
- [ ] Signing in as `demo@spendly.com` / `demo123` redirects (302) to `/profile`
- [ ] After signing in, the navbar shows the user's name and a "Sign out" link, and no longer shows "Sign in" or "Get started"
- [ ] Signing in with the email in mixed case or with surrounding spaces (e.g. `  Demo@Spendly.com `) works
- [ ] A wrong password shows "Invalid email or password." with HTTP 401, and the email field keeps its value while the password field is empty
- [ ] An unregistered email shows the same "Invalid email or password." message with HTTP 401
- [ ] Submitting with email or password blank (browser validation bypassed) shows "Email and password are required." with HTTP 400
- [ ] A user created through `/register` can sign in with the password they chose
- [ ] Visiting `/login` while signed in redirects to `/profile`
- [ ] Visiting `/register` while signed in redirects to `/profile`, and a POST to `/register` while signed in creates no user
- [ ] Clicking "Sign out" redirects to `/login`, shows "You have been signed out.", and the navbar shows "Sign in" and "Get started" again
- [ ] Visiting `/logout` while signed out redirects to `/login` without an error
- [ ] The session cookie contains no password or password hash (in tests, check `session` holds only `user_id` and `user_name`)
- [ ] `pytest` passes, including the new `tests/test_login_logout.py`, which covers successful login, wrong password, unknown email, missing fields, email normalisation, the redirect when already signed in, logout, and logout while signed out
