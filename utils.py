"""Shared helpers: role checks, ownership checks, activity logging, safe redirects."""
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse

from flask import abort, current_app, redirect, request, url_for
from flask_login import current_user

from models.models import ActivityLog, db, utcnow


def roles_required(*roles):
    """Server-side role gate. Unauthenticated -> login page, wrong role -> 403."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                # Flask-Login stores the manager in app.extensions; use that canonical
                # registration point rather than relying on a non-standard app attribute.
                manager = current_app.extensions.get("login_manager")
                if manager is not None:
                    return manager.unauthorized()
                return redirect(url_for("auth.login", next=request.full_path))
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def owned_or_404(model, record_id, owner_field="user_id"):
    """Fetch a record only if the current user owns it; otherwise 404 (never reveal it exists)."""
    record = db.session.get(model, record_id)
    if record is None or getattr(record, owner_field) != current_user.id:
        abort(404)
    return record


def log_activity(action, description, user=None):
    """Add an activity row to the current session. The caller commits."""
    uid = user.id if user is not None else (current_user.id if current_user.is_authenticated else None)
    db.session.add(ActivityLog(user_id=uid, action=action, description=description[:500]))


def safe_next_url(target):
    """Allow only same-site relative paths for ?next= redirects (prevents open redirects)."""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    if "\\" in target:
        return None
    return target


def timeago(value):
    if not value:
        return ""
    seconds = int((utcnow() - value).total_seconds())
    if seconds < 45:
        return "just now"
    if seconds < 3600:
        m = max(1, seconds // 60)
        return f"{m} min ago"
    if seconds < 86400:
        h = seconds // 3600
        return f"{h} hour{'s' if h != 1 else ''} ago"
    if seconds < 86400 * 7:
        d = seconds // 86400
        return f"{d} day{'s' if d != 1 else ''} ago"
    return value.strftime("%d %b %Y")


def client_ip():
    return request.remote_addr or "unknown"
