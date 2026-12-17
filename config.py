"""Application configuration. All secrets come from environment variables / .env."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def load_secret_key(instance_path: str) -> str:
    """Return a stable secret key without ever hardcoding one in source.

    Uses SECRET_KEY from the environment if set; otherwise generates a random key once
    and stores it in instance/secret_key so sessions survive restarts.
    """
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    path = Path(instance_path) / "secret_key"
    if path.exists():
        return path.read_text().strip()
    key = secrets.token_hex(32)
    path.write_text(key)
    return key


class Config:
    # SQLite by default; any SQLAlchemy URL (PostgreSQL, MySQL) works via DATABASE_URL.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///hirelens.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB uploads
    UPLOAD_FOLDER = str(BASE_DIR / "uploads")
    GENERATED_FOLDER = str(BASE_DIR / "generated_resumes")
    ALLOWED_EXTENSIONS = {"pdf", "docx"}

    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"

    # Brute-force protection for the login form
    LOGIN_MAX_FAILURES = 5
    LOGIN_LOCK_SECONDS = 300
