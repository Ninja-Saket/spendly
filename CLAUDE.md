# CLAUDE.md

## Project overview

Spendly is a lightweight personal expense tracker built with Flask and SQLite.

---

## Architecture
```
spendly/
├── app.py              # All routes — single file, no blueprints
├── database/
│   └── db.py           # SQLite helpers: get_db(), init_db(), seed_db(),
│                       #   get_user_by_email(), authenticate_user(), create_user(),
│                       #   get_user_by_id(), get_user_expenses(), get_expense_stats(),
│                       #   get_category_breakdown()
│                       #   (the 3 expense helpers take optional inclusive
│                       #   ISO date_from/date_to bounds — Step 6)
├── templates/
│   ├── base.html       # Shared layout — all templates must extend this
│   └── *.html          # One template per page
├── static/
│   ├── css/
│   │   ├── style.css       # Global styles + tokens (incl. --cat-*, --font-mono)
│   │   ├── landing.css     # Landing-page-only styles
│   │   ├── profile.css     # Profile-page-only styles
│   │   └── analytics.css   # Analytics (coming soon) page styles
│   └── js/
│       └── main.js         # Vanilla JS only
├── tests/                  # pytest suites (fixtures in conftest.py)
└── requirements.txt
```

**Where things belong:**
- New routes → `app.py` only, no blueprints
- DB logic → `database/db.py` only, never inline in routes
- New pages → new `.html` file extending `base.html`
- Page-specific styles → new `.css` file, not inline `<style>` tags

---

## Code style
  
- Python: PEP 8, snake_case for all variables and functions
- Templates: Jinja2 with `url_for()` for every internal link — never hardcode URLs
- Route functions: one responsibility only — fetch data, render template, done
- DB queries: always use parameterized queries (`?` placeholders) — never f-strings in SQL
- Error handling: use `abort()` for HTTP errors, not bare `return "error string"`

---

## Tech constraints

- **Flask only** — no FastAPI, no Django, no other web frameworks
- **SQLite only** — no PostgreSQL, no SQLAlchemy ORM, no external DB
- **Vanilla JS only** — no React, no jQuery, no npm packages
- **No new pip packages** — work within `requirements.txt` as-is unless explicitly told otherwise
- Python 3.10+ assumed — f-strings and `match` statements are fine

---

## Subagent Policy
- Always use a builtin explore subagent for codebase exploration 
  before implementing any new feature
- Always use a subagent to verify test results 
  after any implementation
- When asked to plan, delegate codebase research 
  to a subagent before presenting the plan
- always use a builtin plan subagent in plan mode

---

## Commands
```bash
# Setup
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Run dev server (port 5001)
python app.py

# Run all tests
pytest

# Run a specific test file
pytest tests/test_foo.py

# Run a specific test by name
pytest -k "test_name"

# Run tests with output visible
pytest -s
```

---

## Implemented vs stub routes

| Route | Status |
|---|---|
| `GET /` | Implemented — renders `landing.html` |
| `GET, POST /register` | Implemented — GET renders `register.html`; POST validates and creates the user (Step 2); both redirect to `/profile` if signed in (Step 3) |
| `GET, POST /login` | Implemented — GET renders `login.html` (redirects to `/profile` if signed in); POST authenticates and starts the session (Step 3) |
| `GET /logout` | Implemented — clears the session, flashes, redirects to `/login` (Step 3) |
| `GET /profile` | Implemented — DB-backed (Step 5): auth guard, stale-session redirect, renders `profile.html` with the signed-in user's data from `database/db.py` helpers. Date filter (Step 6): optional `?date_from=`/`?date_to=` (inclusive `YYYY-MM-DD`) plus presets; invalid dates render 400 with an inline error and all-time data; filter state lives only in the URL |
| `GET /analytics` | Implemented — "coming soon" page (`analytics.html`), same auth guard + stale-session redirect as `/profile`. Navbar shows "Analytics" only when signed in, marked `aria-current="page"` on this page (not `"true"`, which the profile date presets use) |
| `GET /terms`, `GET /privacy` | Implemented — static pages |
| `GET /expenses/add` | Stub — Step 7 |
| `GET /expenses/<id>/edit` | Stub — Step 8 |
| `GET /expenses/<id>/delete` | Stub — Step 9 |

**Do not implement a stub route unless the active task explicitly targets that step.**

---

## Warnings and things to avoid

- **Never use raw string returns for stub routes** once a step is implemented — always render a template
- **Never hardcode URLs** in templates — always use `url_for()`
- **Never put DB logic in route functions** — it belongs in `database/db.py`
- **Never install new packages** mid-feature without flagging it — keep `requirements.txt` in sync
- **Never use JS frameworks** — the frontend is intentionally vanilla
- **FK enforcement is manual** — SQLite foreign keys are off by default; `get_db()` must run `PRAGMA foreign_keys = ON` on every connection
- **Category breakdown `percent` values must be ints summing to exactly 100** (largest-remainder rounding) — the profile page's ₹100 grid renders one square per percent
- The app runs on **port 5001**, not the Flask default 5000 — don't change this