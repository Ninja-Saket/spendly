import os
import sqlite3
from datetime import date

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("SPENDLY_DB_PATH", os.path.join(BASE_DIR, "spendly.db"))

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    amount      REAL NOT NULL,
    category    TEXT NOT NULL,
    date        TEXT NOT NULL,
    description TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);
"""

# (day of current month, amount, category, description)
SEED_EXPENSES = (
    (1, 45.50, "Food", "Groceries"),
    (3, 12.00, "Transport", "Bus pass top-up"),
    (5, 120.00, "Bills", "Electricity bill"),
    (8, 30.00, "Health", "Pharmacy"),
    (12, 15.99, "Entertainment", "Movie ticket"),
    (15, 60.25, "Shopping", "New shoes"),
    (20, 9.75, "Other", "Gift wrap"),
    (25, 22.40, "Food", "Dinner out"),
)


def get_db():
    """Return a SQLite connection with dict-like rows and FK enforcement on.

    The caller is responsible for closing the connection.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they don't exist. Safe to call repeatedly."""
    conn = get_db()
    try:
        conn.executescript(SCHEMA)
    finally:
        conn.close()


def seed_db():
    """Insert a demo user and sample expenses, only if no users exist yet."""
    conn = get_db()
    try:
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count > 0:
            return

        today = date.today()
        with conn:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
            )
            user_id = cur.lastrowid
            rows = [
                (user_id, float(amount), category,
                 today.replace(day=day).isoformat(), description)
                for day, amount, category, description in SEED_EXPENSES
            ]
            conn.executemany(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
    finally:
        conn.close()


def get_user_by_email(email):
    """Return the users row for `email`, or None. Caller normalises the email."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, password_hash, created_at "
            "FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    finally:
        conn.close()


def authenticate_user(email, password):
    """Return the users row if the credentials match, else None.

    Caller normalises the email. The password is compared as given.
    """
    user = get_user_by_email(email)
    if user is None:
        return None
    if not check_password_hash(user["password_hash"], password):
        return None
    return user


def create_user(name, email, password):
    """Insert a user with a hashed password and return the new id.

    Raises sqlite3.IntegrityError if the email is already registered.
    """
    conn = get_db()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
        return cur.lastrowid
    finally:
        conn.close()


def get_user_by_id(user_id):
    """Return the users row (id, name, email, created_at) for `user_id`, or None."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()


# --- Step 5: transaction history ---


def _date_params(date_from, date_to):
    """Each bound twice, for the static `(? IS NULL OR date >= ?)` pattern."""
    return (date_from, date_from, date_to, date_to)


def get_user_expenses(user_id, date_from=None, date_to=None):
    """Return `user_id`'s expenses as plain dicts, newest first.

    Each dict has id, date, description, category and amount. Rows are
    ordered by date DESC, then id DESC. Unknown or empty users give [].
    `date_from`/`date_to` are optional inclusive ISO `YYYY-MM-DD` bounds;
    None means unbounded on that side.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount "
            "FROM expenses WHERE user_id = ? "
            "AND (? IS NULL OR date >= ?) "
            "AND (? IS NULL OR date <= ?) "
            "ORDER BY date DESC, id DESC",
            (user_id, *_date_params(date_from, date_to)),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# --- Step 5: summary stats ---


def get_expense_stats(user_id, date_from=None, date_to=None):
    """Return spending stats for `user_id` within an optional date range.

    Keys: `total_spent` (float, rounded to 2 dp), `transaction_count` (int)
    and `top_category` (the category with the largest total, ties broken by
    category name ascending; None when no expenses fall in the range).
    `date_from`/`date_to` are optional inclusive ISO `YYYY-MM-DD` bounds;
    None means unbounded on that side.
    """
    params = (user_id, *_date_params(date_from, date_to))
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS total "
            "FROM expenses WHERE user_id = ? "
            "AND (? IS NULL OR date >= ?) "
            "AND (? IS NULL OR date <= ?)",
            params,
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ? "
            "AND (? IS NULL OR date >= ?) "
            "AND (? IS NULL OR date <= ?) "
            "GROUP BY category "
            "ORDER BY ROUND(SUM(amount), 2) DESC, category ASC LIMIT 1",
            params,
        ).fetchone()
        return {
            "total_spent": round(float(totals["total"]), 2),
            "transaction_count": int(totals["n"]),
            "top_category": top["category"] if top else None,
        }
    finally:
        conn.close()


# --- Step 5: category breakdown ---


def _largest_remainder_percents(totals):
    """Int percents summing to exactly 100 (largest-remainder rounding).

    `totals` must already be ordered total DESC, name ASC; remainder ties go
    to the larger total, then the earlier position. Works in integer paise so
    comparisons are exact.
    """
    if not totals:
        return []
    paise = [max(round(t * 100), 0) for t in totals]
    grand = sum(paise)
    if grand == 0:  # all-zero guard: split evenly, keep sum == 100
        paise, grand = [1] * len(totals), len(totals)
    floors = [p * 100 // grand for p in paise]
    remainders = [p * 100 % grand for p in paise]
    order = sorted(range(len(paise)), key=lambda i: (-remainders[i], -paise[i], i))
    for i in order[:100 - sum(floors)]:
        floors[i] += 1
    return floors


def get_category_breakdown(user_id, date_from=None, date_to=None):
    """Return this user's spend per category with int percents summing to 100.

    A list of {"category", "total", "percent"} dicts, one per category the
    user has spent in, sorted by total DESC then category ASC. `total` is
    rounded to 2 dp. Empty list if no expenses fall in the range.
    `date_from`/`date_to` are optional inclusive ISO `YYYY-MM-DD` bounds;
    None means unbounded on that side.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, ROUND(SUM(amount), 2) AS total "
            "FROM expenses WHERE user_id = ? "
            "AND (? IS NULL OR date >= ?) "
            "AND (? IS NULL OR date <= ?) "
            "GROUP BY category "
            "ORDER BY total DESC, category ASC",
            (user_id, *_date_params(date_from, date_to)),
        ).fetchall()
    finally:
        conn.close()
    percents = _largest_remainder_percents([row["total"] for row in rows])
    return [
        {"category": row["category"], "total": float(row["total"]), "percent": percent}
        for row, percent in zip(rows, percents)
    ]
