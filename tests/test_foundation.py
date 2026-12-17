"""Part 1 tests: auth, roles, CSRF, ownership, real dashboard numbers.
Run:  python -m unittest discover -s tests -v
"""
import os
import re
import sys
import tempfile
import unittest
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import g  # noqa: E402
from flask.testing import FlaskClient  # noqa: E402

from app import create_app  # noqa: E402
from models.models import (ActivityLog, Candidate, Resume, ResumeAnalysis, User, db, utcnow)  # noqa: E402
from utils import owned_or_404, roles_required, safe_next_url  # noqa: E402


class CleanClient(FlaskClient):
    """The tests keep one app context open, so Flask's `g` would leak the signed-in user
    between clients. Real requests each get their own context; this mimics that."""

    def open(self, *args, **kwargs):
        g.pop("_login_user", None)
        try:
            return super().open(*args, **kwargs)
        finally:
            g.pop("_login_user", None)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                               "SECRET_KEY": "test", "UPLOAD_FOLDER": self.tmp.name,
                               "GENERATED_FOLDER": self.tmp.name})

        @self.app.get("/_admin_only")
        @roles_required("admin")
        def _admin_only():
            return "secret"

        @self.app.get("/_resume/<int:rid>")
        def _resume(rid):
            return owned_or_404(Resume, rid).title

        self.app.test_client_class = CleanClient
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()
        self.tmp.cleanup()

    def token(self, client=None, path="/login"):
        html = (client or self.client).get(path).get_data(as_text=True)
        return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)

    def make_user(self, email, role="student", password="Passw0rdX", name="Test User"):
        u = User(name=name, email=email, role=role)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        return u

    def login(self, client, email, password="Passw0rdX"):
        return client.post("/login", data={"email": email, "password": password, "_csrf": self.token(client)})


class AuthTests(Base):
    def test_register_hashes_password_and_logs_in(self):
        r = self.client.post("/register", data={"name": "Asha Rao", "email": "Asha@Example.com", "role": "student",
                                                "password": "Sup3rSecret", "confirm_password": "Sup3rSecret",
                                                "_csrf": self.token(path="/register")})
        self.assertEqual(r.status_code, 302)
        u = User.query.filter_by(email="asha@example.com").one()
        self.assertNotIn("Sup3rSecret", u.password_hash)
        self.assertTrue(u.check_password("Sup3rSecret"))
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_cannot_self_register_as_admin(self):
        r = self.client.post("/register", data={"name": "Eve", "email": "eve@x.io", "role": "admin",
                                                "password": "Sup3rSecret", "confirm_password": "Sup3rSecret",
                                                "_csrf": self.token(path="/register")})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(User.query.count(), 0)

    def test_validation_errors(self):
        r = self.client.post("/register", data={"name": "A", "email": "nope", "role": "student",
                                                "password": "short", "confirm_password": "x",
                                                "_csrf": self.token(path="/register")})
        body = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 400)
        self.assertIn("valid email", body)
        self.assertIn("at least 8", body)

    def test_duplicate_email_rejected(self):
        self.make_user("dup@x.io")
        r = self.client.post("/register", data={"name": "Dup", "email": "DUP@x.io", "role": "student",
                                                "password": "Sup3rSecret", "confirm_password": "Sup3rSecret",
                                                "_csrf": self.token(path="/register")})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(User.query.count(), 1)

    def test_login_logout_and_wrong_password(self):
        self.make_user("a@x.io")
        bad = self.login(self.client, "a@x.io", "wrong")
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(self.login(self.client, "a@x.io").status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
        self.client.post("/logout", data={"_csrf": self.token(path="/dashboard")})
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_login_lockout_after_repeated_failures(self):
        self.make_user("lock@x.io")
        for _ in range(5):
            self.login(self.client, "lock@x.io", "bad")
        self.assertEqual(self.login(self.client, "lock@x.io").status_code, 429)

    def test_deactivated_user_cannot_login(self):
        u = self.make_user("off@x.io")
        u.active = False
        db.session.commit()
        self.assertEqual(self.login(self.client, "off@x.io").status_code, 403)

    def test_csrf_required(self):
        self.assertEqual(self.client.post("/login", data={"email": "a", "password": "b"}).status_code, 400)

    def test_open_redirect_blocked(self):
        for bad in ("https://evil.example", "//evil.example", "/\\evil", "javascript:alert(1)"):
            self.assertIsNone(safe_next_url(bad))
        self.assertEqual(safe_next_url("/dashboard"), "/dashboard")


class PermissionTests(Base):
    def test_admin_route_blocked_for_other_roles(self):
        self.make_user("s@x.io", "student")
        self.make_user("r@x.io", "recruiter")
        self.make_user("ad@x.io", "admin")
        self.assertEqual(self.client.get("/_admin_only").status_code, 302)  # anonymous -> login
        for email, code in (("s@x.io", 403), ("r@x.io", 403), ("ad@x.io", 200)):
            c = self.app.test_client()
            self.login(c, email)
            self.assertEqual(c.get("/_admin_only").status_code, code, email)

    def test_owned_or_404(self):
        a = self.make_user("a@x.io")
        b = self.make_user("b@x.io")
        res = Resume(user_id=a.id, title="A's resume")
        db.session.add(res)
        db.session.commit()
        c = self.app.test_client()
        self.login(c, "b@x.io")

        self.assertEqual(c.get(f"/_resume/{res.id}").status_code, 404)  # B can't see A's resume
        c2 = self.app.test_client()
        self.login(c2, "a@x.io")
        self.assertEqual(c2.get(f"/_resume/{res.id}").get_data(as_text=True), "A's resume")

    def test_sidebar_only_shows_role_links_that_exist(self):
        self.make_user("s@x.io", "student")
        c = self.app.test_client()
        self.login(c, "s@x.io")
        html = c.get("/dashboard").get_data(as_text=True)
        self.assertIn("/profile/", html)
        self.assertNotIn("/admin", html)  # no dead links for unbuilt/unauthorised areas


class DashboardTests(Base):
    def test_empty_state_has_no_fake_numbers(self):
        self.make_user("s@x.io")
        self.login(self.client, "s@x.io")
        html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("No data yet", html)
        self.assertIn("No analyses yet", html)

    def test_student_stats_come_from_database(self):
        a = self.make_user("a@x.io")
        b = self.make_user("b@x.io")
        r1 = Resume(user_id=a.id, title="One", source="built")
        r2 = Resume(user_id=a.id, title="Two", source="uploaded")
        rb = Resume(user_id=b.id, title="Other", source="built")
        db.session.add_all([r1, r2, rb])
        db.session.commit()
        db.session.add_all([
            ResumeAnalysis(user_id=a.id, resume_id=r1.id, ats_score=60, target_role="Dev"),
            ResumeAnalysis(user_id=a.id, resume_id=r2.id, ats_score=80, match_score=70),
            ResumeAnalysis(user_id=b.id, resume_id=rb.id, ats_score=10),  # must not leak into A's numbers
        ])
        db.session.commit()
        from routes.dashboard import build_stats
        stats = {s["key"]: s["value"] for s in build_stats(a)}
        self.assertEqual(stats["analyzed"], 2)
        self.assertEqual(stats["avg_ats"], 70.0)
        self.assertEqual(stats["created"], 1)

    def test_recruiter_and_admin_stats(self):
        rec = self.make_user("r@x.io", "recruiter")
        adm = self.make_user("ad@x.io", "admin")
        db.session.add_all([Candidate(recruiter_id=rec.id, full_name="C1", status="shortlisted"),
                            Candidate(recruiter_id=rec.id, full_name="C2")])
        db.session.commit()
        from routes.dashboard import build_stats
        r = {s["key"]: s["value"] for s in build_stats(rec)}
        self.assertEqual((r["candidates"], r["shortlisted"]), (2, 1))
        a = {s["key"]: s["value"] for s in build_stats(adm)}
        self.assertEqual((a["users"], a["candidates"]), (2, 2))

    def test_admin_sees_aggregates_not_other_users_analyses(self):
        s = self.make_user("s@x.io")
        self.make_user("ad@x.io", "admin")
        res = Resume(user_id=s.id, title="Private resume")
        db.session.add(res)
        db.session.commit()
        db.session.add(ResumeAnalysis(user_id=s.id, resume_id=res.id, ats_score=55, target_role="Secret Role"))
        db.session.commit()
        c = self.app.test_client()
        self.login(c, "ad@x.io")
        html = c.get("/dashboard").get_data(as_text=True)
        self.assertNotIn("Secret Role", html)
        self.assertNotIn("Private resume", html)


class ProfileTests(Base):
    def test_update_profile_and_password(self):
        self.make_user("p@x.io")
        self.login(self.client, "p@x.io")
        t = self.token(path="/profile/")
        r = self.client.post("/profile/update", data={"name": "New Name", "email": "new@x.io", "_csrf": t})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.query.one().email, "new@x.io")
        r = self.client.post("/profile/password", data={"current_password": "wrong", "new_password": "Another1Pass",
                                                        "confirm_new_password": "Another1Pass", "_csrf": t})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/profile/password", data={"current_password": "Passw0rdX", "new_password": "Another1Pass",
                                                        "confirm_new_password": "Another1Pass", "_csrf": t})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(User.query.one().check_password("Another1Pass"))

    def test_email_collision_rejected(self):
        self.make_user("a@x.io")
        self.make_user("b@x.io")
        self.login(self.client, "b@x.io")
        r = self.client.post("/profile/update", data={"name": "B", "email": "a@x.io", "_csrf": self.token(path="/profile/")})
        self.assertEqual(r.status_code, 400)


class LandingTests(Base):
    def test_anonymous_sees_landing_and_signed_in_goes_to_dashboard(self):
        r = self.client.get("/")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Your career deserves a smarter lens", html)
        self.assertIn("/register", html)
        self.make_user("a@x.io")
        self.login(self.client, "a@x.io")
        self.assertEqual(self.client.get("/").status_code, 302)


class ErrorPageTests(Base):
    def test_404_page_renders_for_anonymous_and_signed_in(self):
        self.assertEqual(self.client.get("/nope").status_code, 404)
        self.make_user("a@x.io")
        self.login(self.client, "a@x.io")
        self.assertEqual(self.client.get("/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()
