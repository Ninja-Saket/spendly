# Spec: Registration

## Overview
Make the existing registration page work. Right now `GET /register` only renders `register.html`, and the form posts to a route that does not accept POST. This step adds a `POST /register` handler. It validates the submitted name, email and password, stores a new row in `users` with a werkzeug-hashed password, and redirects to the login page with a success message. Registration is the first user-facing feature built on the Step 1 data layer. Login and logout (Step 3) need a way to create real accounts, so this step comes first.

## Depends on
- **Step 1 — Database setup**: the `users` table, and `get_db()` / `init_db()` in `database/db.py`.

## Routes
- `GET /register`: renders the registration form (exists already, unchanged). Public.
- `POST /register`: validates the form and creates the user. On success it redirects to `GET /login` with a flash message. On failure it re-renders `register.html` with an error and the name and email the user entered. Public.

Both methods are handled by the existing `register()` view (`methods=["GET", "POST"]`). Do not add a separate view function.

## Database changes
No database changes. The `users` table in `database/db.py` already has everything needed:
`id`, `name` (NOT NULL), `email` (NOT NULL UNIQUE), `password_hash` (NOT NULL), `created_at` (default `datetime('now')`).

New helper functions in `database/db.py` (helpers only, no schema change):
- `get_user_by_email(email)` returns the `sqlite3.Row` for that email, or `None`.
- `create_user(name, email, password)` hashes the password with `generate_password_hash` and inserts the row inside a transaction. It returns the new user's `id`. If the email already exists, it raises `sqlite3.IntegrityError` and the caller decides what to do.

Both helpers open their connection with `get_db()` and close it in a `finally` block.

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html`
    - Change the form `action="/register"` to `action="{{ url_for('register') }}"`. The hardcoded URL breaks CLAUDE.md.
    - Fill the name and email inputs back in after a failed submit: `value="{{ name or '' }}"` and `value="{{ email or '' }}"`. Never fill in the password.
    - Add `minlength="8"` to the password input so the browser checks length too.
  - `templates/login.html`
    - Show flashed messages (`get_flashed_messages(with_categories=true)`) above the form. A `success` message uses the new `.auth-success` class. This is display only; login logic stays in Step 3.

## Files to change
- `app.py`
  - Import `request`, `redirect`, `url_for`, `flash` from flask, and `create_user`, `get_user_by_email` from `database.db`.
  - Set `app.secret_key` from the `SPENDLY_SECRET_KEY` env var, with a fixed dev fallback. Flash messages need it, and Step 3 sessions will too.
  - Change `register()` to accept GET and POST, validate the input, call `create_user`, and flash and redirect.
- `database/db.py`: add `get_user_by_email()` and `create_user()`.
- `templates/register.html`: see Templates.
- `templates/login.html`: see Templates.
- `static/css/style.css`: add an `.auth-success` class next to `.auth-error`, using only existing CSS variables (`--accent`, `--accent-light`, `--radius-sm`).

## Files to create
- `tests/test_registration.py`: route tests using the existing `app` and `db_path` fixtures in `tests/conftest.py`.

## New dependencies
No new dependencies. `flask` and `werkzeug` are already in `requirements.txt`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders), never f-strings or `%` in SQL
- Passwords hashed with werkzeug (`generate_password_hash`); never store or log plaintext
- Use CSS variables; never hardcode hex values
- All templates extend `base.html`
- All DB access lives in `database/db.py`; `register()` must not call `get_db()` or run SQL directly
- Use `url_for()` for every internal link and redirect; no hardcoded paths
- Normalise input before validation: `name.strip()`, `email.strip().lower()`. Do not strip the password.
- Validation rules, checked in this order. The first failure is the error shown:
  1. All three fields present and non-empty after stripping: "All fields are required."
  2. Email contains exactly one `@` with non-empty local and domain parts, and the domain contains a `.`: "Please enter a valid email address."
  3. Password is at least 8 characters: "Password must be at least 8 characters."
  4. Email not already registered: "An account with this email already exists."
- Check for duplicates with `get_user_by_email()` first. Also catch `sqlite3.IntegrityError` from `create_user()` in case two requests race, and show the same duplicate-email message.
- Validation failures re-render `register.html` with HTTP status **400**. Success responds with a **302** redirect to `url_for('login')`.
- Success flash message: "Account created — please sign in." with category `success`.
- Do not log the user in automatically. Sessions and login belong to Step 3.
- Do not touch the stub routes (`/logout`, `/profile`, `/expenses/...`).

## Definition of done
- [ ] `python app.py` starts on port 5001 without errors
- [ ] Visiting `/register` shows the form; viewing source shows the form action comes from `url_for` (renders as `/register`)
- [ ] Submitting a valid name, email and 8+ char password redirects to `/login` and shows "Account created — please sign in."
- [ ] The new row exists in `users` with the email lowercased and trimmed, and `password_hash` is a werkzeug hash (starts with `scrypt:` or `pbkdf2:`), not the plaintext
- [ ] Submitting the same email again (in any letter case) re-renders the form with "An account with this email already exists." and adds no second row
- [ ] Submitting with any field blank shows "All fields are required."
- [ ] Submitting `notanemail` (with browser validation bypassed) shows "Please enter a valid email address."
- [ ] Submitting a 7-character password shows "Password must be at least 8 characters."
- [ ] After any failed submit, the name and email fields keep their values and the password field is empty
- [ ] Failed submits return HTTP 400; a successful submit returns HTTP 302
- [ ] Registering `demo@spendly.com` (the seeded user) is rejected as a duplicate
- [ ] `pytest` passes, including the new `tests/test_registration.py` covering success, duplicate, missing fields, bad email and short password
