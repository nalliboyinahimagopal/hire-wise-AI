"""Application configuration and environment settings for HireWise AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Central configuration loaded from environment variables with safe defaults."""

    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    uploads_dir: Path = BASE_DIR / "uploads"
    sample_data_dir: Path = BASE_DIR / "sample_data"
    db_path: Path = BASE_DIR / "data" / "hirewise.db"

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

    smtp_host: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "").strip()
    smtp_app_password: str = os.getenv("SMTP_APP_PASSWORD", "").strip()
    email_demo_mode: bool = os.getenv("EMAIL_DEMO_MODE", "true").lower() in {"1", "true", "yes"}


def get_settings() -> Settings:
    """Return freshly loaded settings and ensure required directories exist."""
    load_dotenv(BASE_DIR / ".env", override=True)
    settings = Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com",
        smtp_port=int(os.getenv("SMTP_PORT", "587") or 587),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_app_password=os.getenv("SMTP_APP_PASSWORD", "").strip(),
        email_demo_mode=os.getenv("EMAIL_DEMO_MODE", "true").lower() in {"1", "true", "yes"},
    )
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.sample_data_dir.mkdir(parents=True, exist_ok=True)
    return settings
