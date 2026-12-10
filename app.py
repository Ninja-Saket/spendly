import calendar
import os
import sqlite3
from datetime import date, datetime, timedelta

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
    get_category_breakdown,
    get_expense_stats,
    get_user_by_email,
    get_user_by_id,
    get_user_expenses,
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


def _member_since(created_at):
    """Format a users.created_at timestamp as 'December 2026' ('' if missing)."""
    if not created_at:
        return ""
    return datetime.fromisoformat(created_at).strftime("%B %Y")


DATE_FORMAT_ERROR = "Dates must be in YYYY-MM-DD format."
DATE_ORDER_ERROR = "Start date must be on or before end date."


def _parse_iso_date(value):
    """'' -> None; YYYY-MM-DD -> date; anything else raises ValueError."""
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _parse_date_filter(args):
    """Validate ?date_from / ?date_to. Return (date_from, date_to, error).

    Bounds are normalised ISO strings or None. On error both bounds are None,
    so the page falls back to all-time data, and `error` is the message.
    """
    try:
        start = _parse_iso_date(args.get("date_from", "").strip())
        end = _parse_iso_date(args.get("date_to", "").strip())
    except ValueError:
        return None, None, DATE_FORMAT_ERROR
    if start and end and start > end:
        return None, None, DATE_ORDER_ERROR
    return (
        start.isoformat() if start else None,
        end.isoformat() if end else None,
        None,
    )


def _date_presets(today):
    """Preset ranges relative to `today`: label, date_from, date_to (ISO or None)."""
    last_day = calendar.monthrange(today.year, today.month)[1]
    return [
        {"label": "All time", "date_from": None, "date_to": None},
        {
            "label": "This month",
            "date_from": today.replace(day=1).isoformat(),
            "date_to": today.replace(day=last_day).isoformat(),
        },
        {
            "label": "Last 30 days",
            "date_from": (today - timedelta(days=29)).isoformat(),
            "date_to": today.isoformat(),
        },
        {
            "label": "This year",
            "date_from": date(today.year, 1, 1).isoformat(),
            "date_to": date(today.year, 12, 31).isoformat(),
        },
    ]


def _date_filter_context(args, date_from, date_to, error):
    """Build the `date_filter` dict for profile.html.

    On error the inputs echo the raw submitted values, while `active` stays
    False (both bounds are None), so the template never runs `short_date` on
    unparsed input. A preset is current when its bounds equal the applied ones.
    """
    if error:
        echo_from, echo_to = args.get("date_from", ""), args.get("date_to", "")
    else:
        echo_from, echo_to = date_from or "", date_to or ""
    presets = [
        {**preset, "current": (preset["date_from"], preset["date_to"]) == (date_from, date_to)}
        for preset in _date_presets(date.today())
    ]
    return {
        "date_from": echo_from,
        "date_to": echo_to,
        "active": bool(date_from or date_to),
        "error": error,
        "presets": presets,
    }


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    user = get_user_by_id(user_id)
    if user is None:
        session.clear()
        return redirect(url_for("login"))

    date_from, date_to, error = _parse_date_filter(request.args)

    return render_template(
        "profile.html",
        user={
            "name": user["name"],
            "email": user["email"],
            "member_since": _member_since(user["created_at"]),
        },
        stats=get_expense_stats(user_id, date_from, date_to),
        transactions=get_user_expenses(user_id, date_from, date_to),
        category_breakdown=get_category_breakdown(user_id, date_from, date_to),
        date_filter=_date_filter_context(request.args, date_from, date_to, error),
    ), 400 if error else 200


@app.route("/analytics")
def analytics():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    if get_user_by_id(user_id) is None:
        session.clear()
        return redirect(url_for("login"))

    return render_template("analytics.html")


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
