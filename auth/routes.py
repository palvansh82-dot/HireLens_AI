"""Login, registration and logout."""
import time

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user, login_required
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from auth.forms import clean_email, validate_registration
from models.models import User, db, utcnow
from utils import client_ip, log_activity, safe_next_url

bp = Blueprint("auth", __name__)

# In-memory failed-login tracker: {(ip, email): [count, first_failure_ts]}.
# Good enough for a single-process deployment; use Redis or a table when scaling out.
_failures = {}
_DUMMY_HASH = generate_password_hash("timing-equalizer")


def _locked(key):
    entry = _failures.get(key)
    if not entry:
        return 0
    count, started = entry
    window = current_app.config["LOGIN_LOCK_SECONDS"]
    if time.time() - started > window:
        _failures.pop(key, None)
        return 0
    if count >= current_app.config["LOGIN_MAX_FAILURES"]:
        return int(window - (time.time() - started)) + 1
    return 0


def _record_failure(key):
    count, started = _failures.get(key, (0, time.time()))
    _failures[key] = [count + 1, started]


@bp.get("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return render_template("landing.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    email = ""
    if request.method == "POST":
        email = clean_email(request.form.get("email"))
        password = request.form.get("password", "")
        key = (client_ip(), email)
        wait = _locked(key)
        if wait:
            flash(f"Too many failed attempts. Try again in {max(1, wait // 60)} minute(s).", "error")
            return render_template("login.html", email=email), 429
        user = User.query.filter_by(email=email).first()
        # Always run one hash check so response time doesn't reveal whether the email exists.
        if user:
            ok = user.check_password(password)
        else:
            check_password_hash(_DUMMY_HASH, password)
            ok = False
        if user and ok:
            if not user.active:
                flash("This account has been deactivated. Contact an administrator.", "error")
                return render_template("login.html", email=email), 403
            _failures.pop(key, None)
            login_user(user, remember=bool(request.form.get("remember")))
            user.last_login_at = utcnow()
            log_activity("login", "Signed in", user=user)
            db.session.commit()
            return redirect(safe_next_url(request.args.get("next")) or url_for("dashboard.index"))
        _record_failure(key)
        flash("Email or password is incorrect.", "error")
        return render_template("login.html", email=email), 401
    return render_template("login.html", email=email)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    data, errors = {"name": "", "email": "", "role": "student"}, {}
    if request.method == "POST":
        data, password, errors = validate_registration(request.form)
        if not errors and User.query.filter_by(email=data["email"]).first():
            errors["email"] = "An account with this email already exists. Sign in instead."
        if not errors:
            user = User(name=data["name"], email=data["email"], role=data["role"])
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.flush()
                log_activity("register", f"Created a {user.role_label.lower()} account", user=user)
                db.session.commit()
            except IntegrityError:  # two sign-ups with the same email at once
                db.session.rollback()
                errors["email"] = "An account with this email already exists. Sign in instead."
            else:
                login_user(user)
                flash(f"Welcome to HireLens AI, {user.first_name}.", "success")
                return redirect(url_for("dashboard.index"))
        flash("Fix the highlighted fields and try again.", "error")
        return render_template("signup.html", data=data, errors=errors), 400
    return render_template("signup.html", data=data, errors=errors)


@bp.post("/logout")
@login_required
def logout():
    log_activity("logout", "Signed out")
    db.session.commit()
    logout_user()
    flash("You're signed out.", "info")
    return redirect(url_for("auth.login"))
