"""Database models for HireLens AI.

Uses only portable SQLAlchemy types so the same models run on SQLite, PostgreSQL or MySQL.
All timestamps are naive UTC.
"""
import sqlite3
from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

ROLES = ("student", "recruiter", "admin")
ROLE_LABELS = {"student": "Student", "recruiter": "Recruiter", "admin": "Admin"}
CANDIDATE_STATUSES = ("new", "shortlisted", "rejected")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _record):
    """SQLite ignores foreign keys (and ON DELETE cascades) unless asked."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student", index=True)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime)

    resumes = db.relationship("Resume", back_populates="owner", cascade="all, delete-orphan")
    analyses = db.relationship("ResumeAnalysis", back_populates="user", cascade="all, delete-orphan")
    candidates = db.relationship("Candidate", back_populates="recruiter", cascade="all, delete-orphan")
    job_descriptions = db.relationship("JobDescription", back_populates="user", cascade="all, delete-orphan")
    cover_letters = db.relationship("CoverLetter", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def is_active(self):  # Flask-Login: deactivated accounts cannot sign in
        return self.active

    @property
    def role_label(self):
        return ROLE_LABELS.get(self.role, self.role.title())

    @property
    def initials(self):
        parts = [p for p in self.name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    @property
    def first_name(self):
        return self.name.split()[0] if self.name.split() else self.name

    def has_role(self, *roles):
        return self.role in roles


class Resume(db.Model):
    """A resume the user uploaded or built. Uploaded files live in UPLOAD_FOLDER."""
    __tablename__ = "resumes"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False, default="Untitled resume")
    source = db.Column(db.String(20), nullable=False, default="built")  # 'built' | 'uploaded'
    original_filename = db.Column(db.String(255))
    stored_filename = db.Column(db.String(255))  # random name on disk, never user-supplied
    file_type = db.Column(db.String(10))  # 'pdf' | 'docx'
    extracted_text = db.Column(db.Text)
    parsed_data = db.Column(db.JSON)  # structured sections (name, skills, experience, ...)
    template = db.Column(db.String(50), default="modern")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    owner = db.relationship("User", back_populates="resumes")
    versions = db.relationship("ResumeVersion", back_populates="resume", cascade="all, delete-orphan",
                               order_by="ResumeVersion.version_number")
    analyses = db.relationship("ResumeAnalysis", back_populates="resume", cascade="all, delete-orphan")


class ResumeVersion(db.Model):
    __tablename__ = "resume_versions"
    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = db.Column(db.Integer, nullable=False, default=1)
    data = db.Column(db.JSON, nullable=False)
    template = db.Column(db.String(50))
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    resume = db.relationship("Resume", back_populates="versions")


class JobDescription(db.Model):
    __tablename__ = "job_descriptions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200))
    company = db.Column(db.String(200))
    text = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(20), default="pasted")  # 'pasted' | 'uploaded'
    extracted_skills = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="job_descriptions")


class ResumeAnalysis(db.Model):
    __tablename__ = "resume_analyses"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    job_description_id = db.Column(db.Integer, db.ForeignKey("job_descriptions.id", ondelete="SET NULL"))
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="SET NULL"))
    target_role = db.Column(db.String(200))
    ats_score = db.Column(db.Float)       # estimated compatibility, 0-100
    match_score = db.Column(db.Float)     # job description match, 0-100
    skill_match = db.Column(db.Float)     # % of required skills found, 0-100
    result = db.Column(db.JSON)           # full structured analysis
    ai_used = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="analyses")
    resume = db.relationship("Resume", back_populates="analyses")
    job_description = db.relationship("JobDescription")


class Candidate(db.Model):
    """A candidate tracked by a recruiter. Private to that recruiter."""
    __tablename__ = "candidates"
    id = db.Column(db.Integer, primary_key=True)
    recruiter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="SET NULL"))
    job_description_id = db.Column(db.Integer, db.ForeignKey("job_descriptions.id", ondelete="SET NULL"))
    full_name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(255))
    application_id = db.Column(db.String(100))
    status = db.Column(db.String(20), nullable=False, default="new", index=True)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    recruiter = db.relationship("User", back_populates="candidates")
    resume = db.relationship("Resume")
    matches = db.relationship("CandidateMatch", back_populates="candidate", cascade="all, delete-orphan",
                              order_by="CandidateMatch.created_at.desc()")


class CandidateMatch(db.Model):
    """Result of comparing the recruiter-entered name with the name found in the resume.

    This is a string-similarity check only. It is not identity verification.
    """
    __tablename__ = "candidate_matches"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    entered_name = db.Column(db.String(200), nullable=False)
    extracted_name = db.Column(db.String(200))
    similarity = db.Column(db.Float)  # None when no name could be extracted
    status = db.Column(db.String(20), nullable=False)  # exact | likely | review | mismatch | unavailable
    extraction_confidence = db.Column(db.String(10))  # high | medium | low | none
    extracted_email = db.Column(db.String(255))
    extracted_phone = db.Column(db.String(50))
    reviewed = db.Column(db.Boolean, default=False, nullable=False)
    review_decision = db.Column(db.String(20))  # accepted | rejected
    review_note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    candidate = db.relationship("Candidate", back_populates="matches")


class CoverLetter(db.Model):
    __tablename__ = "cover_letters"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="SET NULL"))
    job_title = db.Column(db.String(200))
    company = db.Column(db.String(200))
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="cover_letters")


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(60), nullable=False, index=True)
    description = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User")
