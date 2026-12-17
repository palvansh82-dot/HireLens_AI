"""Profile management and password change."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from auth.forms import validate_password_change, validate_profile
from models.models import User, db
from utils import log_activity

bp = Blueprint("profile", __name__, url_prefix="/profile")


def _page(profile_errors=None, password_errors=None, data=None, status=200):
    return render_template("profile.html", profile_errors=profile_errors or {},
                           password_errors=password_errors or {},
                           data=data or {"name": current_user.name, "email": current_user.email}), status


@bp.get("/")
@login_required
def index():
    return _page()


@bp.post("/update")
@login_required
def update():
    data, errors = validate_profile(request.form)
    if not errors:
        other = User.query.filter(User.email == data["email"], User.id != current_user.id).first()
        if other:
            errors["email"] = "Another account already uses this email."
    if errors:
        flash("Fix the highlighted fields and try again.", "error")
        return _page(profile_errors=errors, data=data, status=400)
    current_user.name, current_user.email = data["name"], data["email"]
    log_activity("profile_update", "Updated profile details")
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Another account already uses this email.", "error")
        return _page(profile_errors={"email": "Another account already uses this email."}, data=data, status=400)
    flash("Profile saved.", "success")
    return redirect(url_for("profile.index"))


@bp.post("/password")
@login_required
def password():
    new, errors = validate_password_change(request.form, current_user)
    if errors:
        flash("Password not changed. Fix the highlighted fields.", "error")
        return _page(password_errors=errors, status=400)
    current_user.set_password(new)
    log_activity("password_change", "Changed account password")
    db.session.commit()
    flash("Password changed.", "success")
    return redirect(url_for("profile.index"))
