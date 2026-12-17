"""Server-side validation for auth and profile forms (no extra dependencies)."""
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
SELF_SERVICE_ROLES = ("student", "recruiter")  # admins are created from the CLI only


def clean_email(value):
    return (value or "").strip().lower()


def clean_name(value):
    return " ".join((value or "").split())


def check_name(name):
    if len(name) < 2:
        return "Enter your full name (at least 2 characters)."
    if len(name) > 120:
        return "Name must be 120 characters or fewer."
    return None


def check_email(email):
    if not email or len(email) > 255 or not EMAIL_RE.match(email):
        return "Enter a valid email address."
    return None


def check_password(password):
    if len(password) < 8:
        return "Use at least 8 characters."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Include at least one letter and one number."
    return None


def validate_registration(form):
    data = {
        "name": clean_name(form.get("name")),
        "email": clean_email(form.get("email")),
        "role": form.get("role", "student"),
    }
    password = form.get("password", "")
    errors = {}
    if (e := check_name(data["name"])):
        errors["name"] = e
    if (e := check_email(data["email"])):
        errors["email"] = e
    if (e := check_password(password)):
        errors["password"] = e
    elif password != form.get("confirm_password", ""):
        errors["confirm_password"] = "Passwords do not match."
    if data["role"] not in SELF_SERVICE_ROLES:
        errors["role"] = "Choose Student or Recruiter."
    return data, password, errors


def validate_profile(form):
    data = {"name": clean_name(form.get("name")), "email": clean_email(form.get("email"))}
    errors = {}
    if (e := check_name(data["name"])):
        errors["name"] = e
    if (e := check_email(data["email"])):
        errors["email"] = e
    return data, errors


def validate_password_change(form, user):
    errors = {}
    current = form.get("current_password", "")
    new = form.get("new_password", "")
    if not user.check_password(current):
        errors["current_password"] = "Current password is incorrect."
    if (e := check_password(new)):
        errors["new_password"] = e
    elif new == current:
        errors["new_password"] = "Choose a password you haven't used here before."
    elif new != form.get("confirm_new_password", ""):
        errors["confirm_new_password"] = "Passwords do not match."
    return new, errors
