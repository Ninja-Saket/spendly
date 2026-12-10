# Spec: Backend Routes for Profile Page

## Overview
Step 4 shipped a fully designed `/profile` page that renders hardcoded `PROFILE_*` constants from `app.py`. Because of that, every signed-in user sees "Demo User / demo@spendly.com" and the same twelve expenses. This step connects the page to the database. The page will show the signed-in user's own name, email and member-since month, their all-time spending stats, their expenses newest first, and a category breakdown whose integer percentages sum to exactly 100 for the ₹100 grid. The new query helpers live in `database/db.py`. The route only fetches data and renders the template, and the hardcoded constants are deleted. The template already handles the empty state, so a newly registered user sees an empty ₹100 grid instead of the demo data.

## Depends on
- Step 1: Database setup (`users` and `expenses` tables, `get_db()`, `seed_db()`)
- Step 2: Registration (real users exist besides the demo user)
- Step 3: Login and logout (`session["user_id"]` identifies the signed-in user)
- Step 4: Profile page design (`templates/profile.html` and its context contract)

## Routes
No new routes. One existing route changes:
- `GET /profile`: render the profile page from the signed-in user's database rows. Logged-in users only.
  - No `user_id` in the session → `redirect(url_for("login"))`. This is unchanged.
  - The `user_id` in the session has no matching `users` row (a stale session) → `session.clear()` and `redirect(url_for("login"))`.

## Database changes
No database changes. The existing `users` columns are enough: `id`, `name`, `email` and `created_at`. So are the existing `expenses` columns: `id`, `user_id`, `amount`, `category`, `date` and `description`.

New query helpers in `database/db.py`. Each one opens its own connection with `get_db()`, closes it in `finally`, and uses `?` placeholders only.

| Helper | Returns |
|---|---|
| `get_user_by_id(user_id)` | The `users` row (`id, name, email, created_at`), or `None` |
| `get_user_expenses(user_id)` | A list of dicts with `id, date, description, category, amount`. Ordered by `date DESC, id DESC`. Only this user's rows. |
| `get_expense_stats(user_id)` | `{"total_spent": float, "transaction_count": int, "top_category": str \| None}`. `total_spent` is rounded to 2 dp. `top_category` is the category with the largest total, with ties broken by category name ascending. It is `None` when there are no expenses. |
| `get_category_breakdown(user_id)` | A list of `{"category", "total", "percent"}` with one entry per category the user has spent in. Sorted by `total DESC`, then category name ascending. `total` is rounded to 2 dp. `percent` is an `int`, and the values sum to **exactly 100** (see the rounding rule below). An empty list if there are no expenses. |

Percent rounding uses the **largest-remainder method**:
1. Floor each category's `total / grand_total * 100`.
2. Give the leftover points (`100 - sum(floors)`) one at a time to the categories with the largest fractional remainders. Break ties by larger total, then by category name ascending.

Put this in a small private pure function, for example `_largest_remainder_percents(totals)`, so it can be unit-tested without a database.

Do the aggregation (`SUM`, `COUNT`, `GROUP BY category`) in SQL. Only the percent rounding runs in Python.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html` should need no structural changes. Its context contract stays the same:
  - `user.name`, `user.email`, `user.member_since`
  - `stats.total_spent`, `stats.transaction_count`, `stats.top_category`
  - `transactions[*].date`, `.description`, `.category`, `.amount`
  - `category_breakdown[*].category`, `.total`, `.percent`

  Only touch the template if a real mismatch appears during implementation, such as a value the database returns as `None`.

## Files to change
- `database/db.py`: add `get_user_by_id`, `get_user_expenses`, `get_expense_stats`, `get_category_breakdown` and the private largest-remainder helper.
- `app.py`:
  - Delete `PROFILE_USER`, `PROFILE_TRANSACTIONS`, `PROFILE_STATS`, `PROFILE_CATEGORY_BREAKDOWN` and the "Step 4: hardcoded profile data" comment block.
  - Import the new helpers.
  - Rewrite `profile()` to look up the user, handle a stale session, build `member_since`, call the three expense helpers and render.
  - `member_since` is the user's `created_at` formatted as `"<Month> <YYYY>"`, for example `"December 2026"`. This formatting is presentation, so a small helper or Jinja filter in `app.py` is fine.
- `tests/test_profile.py`: stop importing the `PROFILE_*` constants.
  - Assert against the seeded demo user's database data instead (`SEED_EXPENSES` in `database/db.py`).
  - Keep every existing rendering and quality test: hex and inline-style checks, grid accessibility, badge classes, filters, ordering.
  - Turn the data-consistency tests (breakdown matches transactions, percents sum to 100, top category comes first, dates newest first) into tests of the new helpers.
  - Rewrite `test_empty_state` to sign in as a newly registered user with no expenses. Don't monkeypatch the constants.
- `tests/test_db.py`: add tests for the new helpers. They must cover:
  - user isolation: user A never sees user B's expenses
  - ordering
  - the empty-user case
  - `get_user_by_id` with an unknown id
  - largest-remainder edge cases: a single category gives 100; three equal totals give 34/33/33; percents always sum to 100
- `CLAUDE.md`:
  - Update the `/profile` row of the route table to "Implemented — DB-backed (Step 5)".
  - Remove the stale "`database/db.py` is currently empty" warning.
  - List the new helpers in the architecture comment for `db.py`.

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs. Use raw `sqlite3` through `get_db()`.
- Parameterised queries only (`?` placeholders). Never use f-strings or `%`-formatting in SQL.
- Passwords hashed with werkzeug. Auth doesn't change in this step.
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`.
- Keep all database access in `database/db.py`. The `profile()` route must not call `get_db()` or contain SQL.
- The route does one thing: guard, fetch, render. Aggregation and rounding belong in the database layer.
- Every query that reads `expenses` must filter by `user_id = ?`. No query may return another user's rows.
- Always close connections, using `try`/`finally` as the existing helpers do.
- Don't implement Steps 7–9. The `add_expense`, `edit_expense` and `delete_expense` stubs stay as they are.
- Don't change the seed data or the schema.
- Keep the app on port 5001.

## Definition of done
- [ ] Visiting `/profile` while signed out redirects to `/login`.
- [ ] Signing in as `demo@spendly.com` / `demo123` and visiting `/profile` returns HTTP 200 and shows "Demo User", "demo@spendly.com" and a "Member since <Month> <YYYY>" matching the account's `created_at`.
- [ ] The demo user's page shows exactly the 8 seeded expenses, newest date first, with amounts formatted by the `inr` filter.
- [ ] "Total spent" equals the sum of the demo user's expenses, which is ₹315.89 for the current seed data. "Expenses" shows 8. "Top category" is Bills.
- [ ] The ₹100 grid renders exactly 100 squares, the legend lists one row per category the user spent in, and the legend percentages sum to 100.
- [ ] Registering a new account and signing in shows that user's own name and email, "Expenses" 0, "Top category" —, the empty ₹100 grid and the "No expenses yet" note. None of the demo user's data appears.
- [ ] Deleting the signed-in user's row from the database and then reloading `/profile` redirects to `/login` instead of erroring.
- [ ] `grep -n "PROFILE_" app.py tests/` returns nothing.
- [ ] `grep -n "get_db\|SELECT" app.py` returns no matches inside `profile()`.
- [ ] `pytest` passes with no failures.
