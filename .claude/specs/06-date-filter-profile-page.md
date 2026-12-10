# Spec: Date Filter for Profile Page

## Overview
Step 5 connected `/profile` to the database, but every figure on the page is all-time. That includes the headline stats, the ₹100 grid, the category breakdown and the expense list. This step adds a date filter so a user can answer questions like "where did my money go this month?".

The filter is a plain GET form on the profile page with two optional dates (`date_from` and `date_to`, both inclusive) and a row of preset links: All time, This month, Last 30 days and This year. The chosen range is carried in the URL query string, so a filtered view can be bookmarked and reloaded and needs no JavaScript.

Every figure on the page respects the range: total spent, expense count, top category, the ₹100 grid, the breakdown legend and the expense table.

The three expense helpers in `database/db.py` gain optional date bounds. The route only parses the query, fetches and renders. With no filter, the page behaves exactly as it does after Step 5.

## Depends on
- Step 1: Database setup. `expenses.date` is stored as ISO `YYYY-MM-DD` text, so string comparison orders correctly.
- Step 3: Login and logout. `session["user_id"]` identifies the signed-in user.
- Step 4: Profile page design (`templates/profile.html`, `static/css/profile.css`).
- Step 5: Backend routes for the profile page (`get_user_expenses`, `get_expense_stats`, `get_category_breakdown`).

## Routes
No new routes. One existing route changes:
- `GET /profile`: now accepts optional query parameters `date_from` and `date_to`. Logged-in users only.
  - The auth guard and the stale-session redirect are unchanged from Step 5.
  - Both parameters are optional. An empty or missing value means that side of the range has no limit.
  - Each value must be a valid `YYYY-MM-DD` date. Parse it strictly with `datetime.strptime(value, "%Y-%m-%d")`, not `date.fromisoformat`, which also accepts other formats on Python 3.11+. Pass the normalised `date.isoformat()` string to the database helpers, never the raw query value.
  - Validation errors:
    - A malformed date, for example `?date_from=banana` or `?date_to=2026-13-40`, gives the message "Dates must be in YYYY-MM-DD format."
    - `date_from` later than `date_to` gives the message "Start date must be on or before end date."

    On either error, render the page with status **400**, as `register()` does for form errors. Show the message inline above the filter, keep the submitted values in the inputs, and show **all-time** data. Don't redirect and don't use a bare string return.
  - Filter state lives only in the URL. Don't store it in the session.

## Database changes
No schema changes.

Change the signatures of three existing helpers in `database/db.py`. Both new arguments are optional, so existing callers and tests keep working.

| Helper | New signature |
|---|---|
| `get_user_expenses` | `get_user_expenses(user_id, date_from=None, date_to=None)` |
| `get_expense_stats` | `get_expense_stats(user_id, date_from=None, date_to=None)` |
| `get_category_breakdown` | `get_category_breakdown(user_id, date_from=None, date_to=None)` |

- `date_from` and `date_to` are ISO `YYYY-MM-DD` strings or `None`. Both bounds are **inclusive**: `date >= date_from AND date <= date_to`.
- `None` means that side has no limit. With both set to `None`, each helper returns exactly what it returns today.
- Keep the SQL **static**. Express the optional bounds with placeholders, for example:
  ```sql
  WHERE user_id = ?
    AND (? IS NULL OR date >= ?)
    AND (? IS NULL OR date <= ?)
  ```
  Pass each bound twice. Don't build the SQL with f-strings, `%` or string concatenation of user input.
- Every query in a helper must apply the same range, including the top-category query in `get_expense_stats`. Otherwise the stats and the breakdown could disagree.
- Existing guarantees still hold for any range:
  - Ordering stays `date DESC, id DESC` and category totals stay `total DESC, category ASC`.
  - `percent` values are ints that sum to exactly 100, via `_largest_remainder_percents`.
  - A range with no matching expenses returns `[]`, or `{"total_spent": 0.0, "transaction_count": 0, "top_category": None}` from `get_expense_stats`.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter bar between the identity band and the ₹100 grid section:
    - a `<form method="get" action="{{ url_for('profile') }}">`
    - two labelled `<input type="date">` fields named `date_from` and `date_to`, pre-filled with the active values
    - an "Apply" submit button
    - a "Clear" link to `url_for('profile')`, shown only when a filter is active
  - Add a row of preset links built with `url_for('profile', date_from=..., date_to=...)`:
    - "All time" links to plain `url_for('profile')`.
    - The preset matching the current range gets `aria-current="true"` and an active style. When no filter is set, "All time" is the current one.
  - When `date_filter.error` is set, show it in an element with `role="alert"` above the form.
  - `ledger-period`:
    - With a filter, show the selected range. Open-ended sides read "Start" or "Today", for example `01 Dec 2026 – 31 Dec 2026` or `Start – 15 Dec 2026`.
    - Without a filter, keep the current behaviour (the oldest to newest transaction date).
  - Filtered empty state: when a filter is active and the range has no expenses, show "No expenses in this date range." with a "Clear filter" link to `url_for('profile')` in both the grid section and the recent-expenses section. Show the empty ₹100 grid as today. Keep the "No expenses yet. Add your first one" message for an unfiltered user who has no expenses at all.
  - The section title "Recent expenses" is unchanged.
  - New template context, added alongside the existing `user`, `stats`, `transactions` and `category_breakdown`:
    ```
    date_filter = {
        "date_from": "YYYY-MM-DD" or "",   # value to echo in the input
        "date_to":   "YYYY-MM-DD" or "",
        "active":    bool,                  # True if either bound applied
        "error":     str or None,
        "presets":   [{"label", "date_from", "date_to", "current": bool}, ...],
    }
    ```

## Files to change
- `database/db.py`: add the optional `date_from` / `date_to` arguments to `get_user_expenses`, `get_expense_stats` and `get_category_breakdown` using static, parameterised SQL. Update their docstrings.
- `app.py`:
  - Add `_parse_date_filter(args)`. It returns the normalised `date_from`, `date_to` (ISO string or `None`) and an error message or `None`. It is input validation, like `_validate_registration`.
  - Add `_date_presets(today)`. It returns the preset list. Each preset's `today` comes from `date.today()`, so tests can pass a fixed date.
    - **This month:** the 1st to the last day of the current month.
    - **Last 30 days:** `today - 29 days` to `today`.
    - **This year:** 01 Jan to 31 Dec of the current year.
    - **All time:** no bounds.
  - Update `profile()`: guard, parse the filter, call the three helpers with the bounds, build `date_filter` and render with status 400 when the filter has an error. No SQL and no `get_db()` in the route.
- `templates/profile.html`: add the filter bar, presets, error message, range label and filtered empty state described above.
- `static/css/profile.css`: add styles for the filter bar, preset links (including the active state), date inputs and the error message.
  - Use existing tokens only (`--ink*`, `--paper*`, `--accent*`, `--danger*`, `--border*`, `--radius-*`, `--font-*`).
  - Add no hex values and no inline `<style>`.
  - The bar must wrap cleanly at phone width.
- `tests/test_db.py`: add tests for the bounded helpers:
  - from only, to only, both bounds
  - inclusive edges (an expense dated exactly on `date_from` or `date_to` is included)
  - a range with no matches
  - user isolation under a filter
  - percents summing to 100 under a filter
  - stats and breakdown agreeing on the top category for the same range
  - `None` bounds matching the unfiltered result
- `tests/test_profile.py`: add route tests:
  - A filtered view shows only in-range expenses and the matching totals.
  - A malformed date returns 400 with the format error and all-time data.
  - `date_from > date_to` returns 400 with the ordering error.
  - The inputs echo the submitted values.
  - Preset links are present, and the active one has `aria-current`.
  - The filtered empty state shows "No expenses in this date range." and not "Add your first one".
  - No filter renders exactly as before.
  - A signed-out request with filter params still redirects to `/login`.
- `CLAUDE.md`:
  - Update the `/profile` route-table row to mention the date filter (Step 6).
  - Note the optional `date_from` / `date_to` arguments in the `db.py` architecture comment.

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs. Use raw `sqlite3` through `get_db()`.
- Parameterised queries only (`?` placeholders). Never use f-strings, `%`-formatting or concatenation in SQL, even for the optional bounds.
- Passwords hashed with werkzeug. Auth doesn't change in this step.
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`.
- Every internal link and the form `action` use `url_for()`.
- Keep all database access in `database/db.py`. `profile()` stays guard → parse → fetch → render.
- Every query that reads `expenses` still filters by `user_id = ?`.
- Always close connections in `try`/`finally`.
- Vanilla HTML only. The filter must work with JavaScript disabled, so don't add any JS for it.
- Don't store the filter in the session. The URL is the only source of filter state.
- Don't implement Steps 7–9. The `add_expense`, `edit_expense` and `delete_expense` stubs stay as they are.
- Don't change the schema or the seed data.
- Keep the app on port 5001.

## Definition of done
- [ ] Signed out, visiting `/profile?date_from=2026-01-01` redirects to `/login`.
- [ ] Signed in as `demo@spendly.com` / `demo123`, `/profile` with no query string looks exactly as it did after Step 5: 8 expenses, ₹315.89 total, top category Bills and the "All time" preset marked current.
- [ ] Setting both dates to the 3rd of the current month and clicking Apply changes the URL to `/profile?date_from=…&date_to=…`. The page shows exactly 1 expense ("Bus pass top-up"), Total spent ₹12.00, Expenses 1, Top category Transport, a ₹100 grid of 100 Transport squares and one legend row at 100%.
- [ ] Setting only `date_from` to the 20th of the current month shows only the expenses dated on or after the 20th ("Gift wrap" and "Dinner out"). Both boundary dates are included.
- [ ] For any range, the legend percentages sum to 100 and the grid has exactly 100 squares.
- [ ] Clicking "This month" shows all 8 seeded expenses and marks "This month" as current. Clicking "All time" removes the query string.
- [ ] A range with no expenses, for example a single date in 2000, shows "No expenses in this date range." with a "Clear filter" link, Expenses 0 and Top category —. It doesn't show "Add your first one".
- [ ] `/profile?date_from=banana` returns HTTP 400. It shows "Dates must be in YYYY-MM-DD format." and all-time data, and doesn't error.
- [ ] `/profile?date_from=2026-12-31&date_to=2026-01-01` returns HTTP 400 with "Start date must be on or before end date."
- [ ] Reloading a filtered URL keeps the same filter, and the date inputs show the active values.
- [ ] A newly registered user with no expenses and no filter still sees "No expenses yet. Add your first one".
- [ ] The filter works with JavaScript disabled in the browser.
- [ ] `grep -n "get_db\|SELECT" app.py` returns no matches inside `profile()`.
- [ ] `grep -nE 'f"[^"]*(SELECT|WHERE)' database/db.py` returns nothing.
- [ ] `grep -n "#[0-9a-fA-F]\{3,6\}" static/css/profile.css` returns no new matches.
- [ ] `pytest` passes with no failures.
