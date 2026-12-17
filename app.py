"""HireLens AI – application factory.

Run locally:   flask --app app run --debug
Create admin:  flask --app app create-admin
"""
import importlib
import os
import secrets

import click
from flask import Flask, abort, render_template, request, session
from flask_login import LoginManager, current_user

import navigation
from config import Config, load_secret_key
from models.models import ROLE_LABELS, User, db
from utils import timeago

# Feature blueprints are registered if their module exists, so the app runs after every build part.
CORE_BLUEPRINTS = ["auth.routes", "routes.dashboard", "routes.profile"]
OPTIONAL_BLUEPRINTS = ["routes.analyzer", "routes.resume_builder", "routes.tools",
                       "routes.recruiter", "routes.admin"]


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)
    for folder in (app.config["UPLOAD_FOLDER"], app.config["GENERATED_FOLDER"]):
        os.makedirs(folder, exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(app.instance_path)

    db.init_app(app)
    login_manager = LoginManager(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Sign in to continue."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id)) if str(user_id).isdigit() else None
        return user if user and user.active else None  # deactivated users lose access immediately

    _register_blueprints(app)
    _register_security(app)
    _register_template_helpers(app)
    _register_errors(app)
    _register_cli(app)

    with app.app_context():
        db.create_all()
    return app


def _register_blueprints(app):
    for name in CORE_BLUEPRINTS:
        app.register_blueprint(importlib.import_module(name).bp)
    for name in OPTIONAL_BLUEPRINTS:
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:  # a real missing dependency inside the module: surface it
                raise
            continue
        app.register_blueprint(module.bp)


def _register_security(app):
    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return session["_csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token") or ""
            expected = session.get("_csrf", "")
            # Reject when the session has no token at all (empty == empty must not pass).
            if not expected or not secrets.compare_digest(sent, expected):
                abort(400, description="Your session expired. Reload the page and try again.")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if current_user.is_authenticated and request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp


def _register_template_helpers(app):
    app.jinja_env.filters["timeago"] = timeago
    app.jinja_env.globals["ICONS"] = navigation.ICONS
    app.jinja_env.globals["endpoint_exists"] = navigation.endpoint_exists

    @app.context_processor
    def inject():
        return dict(
            app_name="HireLens AI",
            tagline="Your Career Deserves a Smarter Lens.",
            nav_sections=navigation.nav_for(current_user.role) if current_user.is_authenticated else [],
            ai_configured=bool(app.config.get("GEMINI_API_KEY")),
            role_labels=ROLE_LABELS,
        )


def _register_errors(app):
    messages = {
        400: ("Request not accepted", None),
        403: ("You don't have access to this page", "Your role doesn't include this area."),
        404: ("Page not found", "The page doesn't exist, or it belongs to another account."),
        413: ("File too large", "Uploads are limited to 10 MB. Compress the file or upload a smaller one."),
        500: ("Something went wrong on our side", "The error was logged. Try again in a moment."),
    }

    def make_handler(code):
        title, detail = messages[code]

        def handler(err):
            if code == 500:
                db.session.rollback()
            desc = detail or getattr(err, "description", "") or "Reload the page and try again."
            return render_template("error.html", code=code, title=title, detail=desc), code
        return handler

    for code in messages:
        app.register_error_handler(code, make_handler(code))


def _register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--name", default="Administrator", show_default=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an admin account (admins can't self-register)."""
        from auth.forms import check_email, check_password, clean_email
        email = clean_email(email)
        problem = check_email(email) or check_password(password)
        if problem:
            raise click.ClickException(problem)
        if User.query.filter_by(email=email).first():
            raise click.ClickException("That email is already registered.")
        user = User(name=name, email=email, role="admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin created: {email}")

    @app.cli.command("create-demo-users")
    def create_demo_users():
        """Create one account per role for local testing. Not for production."""
        accounts = [("Demo Student", "student@hirelens.test", "student"),
                    ("Demo Recruiter", "recruiter@hirelens.test", "recruiter"),
                    ("Demo Admin", "admin@hirelens.test", "admin")]
        for name, email, role in accounts:
            if User.query.filter_by(email=email).first():
                click.echo(f"exists   {email}")
                continue
            user = User(name=name, email=email, role=role)
            user.set_password("HireLens123")
            db.session.add(user)
            click.echo(f"created  {email}  (password: HireLens123)")
        db.session.commit()


if __name__ == "__main__":
    create_app().run(debug=True)
