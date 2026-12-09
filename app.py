import os
import sqlite3
from datetime import date

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database.db import (
    authenticate_user,
    create_user,
    get_user_by_email,
    init_db,
    seed_db,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SPENDLY_SECRET_KEY", "spendly-dev-secret-change-me")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


# ------------------------------------------------------------------ #
# Template filters                                                    #
# ------------------------------------------------------------------ #

@app.template_filter("inr")
def format_inr(value):
    """Format a number as rupees with Indian digit grouping.

    17837.5 -> '₹17,837.50', 123456.7 -> '₹1,23,456.70'.
    """
    value = value or 0
    sign = "-" if value < 0 else ""
    rupees, paise = f"{abs(value):.2f}".split(".")
    if len(rupees) > 3:
        head, tail = rupees[:-3], rupees[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        rupees = ",".join(groups + [tail])
    return f"{sign}₹{rupees}.{paise}"


@app.template_filter("short_date")
def format_short_date(value):
    """Format an ISO date (string or date) as '07 Dec 2026'."""
    if not value:
        return ""
    if isinstance(value, str):
        value = date.fromisoformat(value)
    return value.strftime("%d %b %Y")


@app.template_filter("initials")
def format_initials(name):
    """Return up to two initials: 'Demo User' -> 'DU', 'alice' -> 'A'."""
    parts = (name or "").split()
    if not parts:
        return ""
    letters = parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")
    return letters.upper()


with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


DUPLICATE_EMAIL_ERROR = "An account with this email already exists."
LOGIN_REQUIRED_ERROR = "Email and password are required."
LOGIN_INVALID_ERROR = "Invalid email or password."


# ------------------------------------------------------------------ #
# Step 4: hardcoded profile data — replaced by DB queries in Step 5   #
# ------------------------------------------------------------------ #

PROFILE_USER = {
    "name": "Demo User",
    "email": "demo@spendly.com",
    "member_since": "March 2026",
}

# Keys mirror the `expenses` columns; newest first.
PROFILE_TRANSACTIONS = [
    {"date": "2026-12-07", "description": "Groceries — BigBasket", "category": "Food", "amount": 2340.50},
    {"date": "2026-12-06", "description": "Uber to airport", "category": "Transport", "amount": 845.00},
    {"date": "2026-12-05", "description": "Electricity bill", "category": "Bills", "amount": 2860.00},
    {"date": "2026-12-04", "description": "Pharmacy — vitamins", "category": "Health", "amount": 1215.75},
    {"date": "2026-12-03", "description": "Movie tickets", "category": "Entertainment", "amount": 780.00},
    {"date": "2026-12-02", "description": "Running shoes", "category": "Shopping", "amount": 3499.00},
    {"date": "2026-12-01", "description": "Broadband — monthly", "category": "Bills", "amount": 1199.00},
    {"date": "2026-11-29", "description": "Dinner with friends", "category": "Food", "amount": 1860.00},
    {"date": "2026-11-27", "description": "Metro card top-up", "category": "Transport", "amount": 500.00},
    {"date": "2026-11-25", "description": "Birthday gift", "category": "Other", "amount": 1250.00},
    {"date": "2026-11-22", "description": "Swiggy order", "category": "Food", "amount": 489.25},
    {"date": "2026-11-20", "description": "Mobile postpaid bill", "category": "Bills", "amount": 999.00},
]

PROFILE_STATS = {
    "total_spent": 17837.50,
    "transaction_count": 12,
    "top_category": "Bills",
}

# Sorted by total, descending. `percent` is an int and the values sum to
# exactly 100 (largest-remainder rounding): the ₹100 grid draws one square
# per percent.
PROFILE_CATEGORY_BREAKDOWN = [
    {"category": "Bills", "total": 5058.00, "percent": 28},
    {"category": "Food", "total": 4689.75, "percent": 26},
    {"category": "Shopping", "total": 3499.00, "percent": 20},
    {"category": "Transport", "total": 1345.00, "percent": 8},
    {"category": "Other", "total": 1250.00, "percent": 7},
    {"category": "Health", "total": 1215.75, "percent": 7},
    {"category": "Entertainment", "total": 780.00, "percent": 4},
]


def _validate_registration(name, email, password):
    """Return the first validation error message, or None if input is valid."""
    if not name or not email or not password.strip():
        return "All fields are required."

    if email.count("@") != 1:
        return "Please enter a valid email address."
    local, domain = email.split("@")
    if not local or not domain or "." not in domain:
        return "Please enter a valid email address."

    if len(password) < 8:
        return "Password must be at least 8 characters."

    return None


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    error = _validate_registration(name, email, password)
    if error is None and get_user_by_email(email) is not None:
        error = DUPLICATE_EMAIL_ERROR
    if error is None:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = DUPLICATE_EMAIL_ERROR

    if error is not None:
        return render_template(
            "register.html", error=error, name=name, email=email
        ), 400

    flash("Account created — please sign in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("profile"))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "login.html", error=LOGIN_REQUIRED_ERROR, email=email
        ), 400

    user = authenticate_user(email, password)
    if user is None:
        return render_template(
            "login.html", error=LOGIN_INVALID_ERROR, email=email
        ), 401

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("profile"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template(
        "profile.html",
        user=PROFILE_USER,
        stats=PROFILE_STATS,
        transactions=PROFILE_TRANSACTIONS,
        category_breakdown=PROFILE_CATEGORY_BREAKDOWN,
    )


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
