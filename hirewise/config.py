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

    ai_provider: str = os.getenv("AI_PROVIDER", "groq").strip().lower() or "groq"
    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile"

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    smtp_host: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "").strip()
    smtp_app_password: str = os.getenv("SMTP_APP_PASSWORD", "").strip()
    email_demo_mode: bool = os.getenv("EMAIL_DEMO_MODE", "true").lower() in {"1", "true", "yes"}


def get_settings() -> Settings:
    """Return freshly loaded settings and ensure required directories exist."""
    load_dotenv(BASE_DIR / ".env", override=True)
    provider = os.getenv("AI_PROVIDER", "groq").strip().lower()
    if provider not in {"groq", "gemini", "auto"}:
        provider = "groq"

    settings = Settings(
        ai_provider=provider,
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
        or "llama-3.3-70b-versatile",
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


def _upsert_env_vars(updates: dict[str, str], env_path: Path | None = None) -> Path:
    """Update or insert key=value pairs in a .env file while preserving other lines."""
    target = env_path or (BASE_DIR / ".env")
    if target.exists():
        lines = target.read_text(encoding="utf-8").splitlines()
    elif (BASE_DIR / ".env.example").exists():
        lines = (BASE_DIR / ".env.example").read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    seen: set[str] = set()
    updated_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        replaced = False
        for key, value in updates.items():
            if stripped.startswith(f"{key}="):
                updated_lines.append(f"{key}={value}")
                seen.add(key)
                replaced = True
                break
        if not replaced:
            updated_lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            updated_lines.append(f"{key}={value}")

    target.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    for key, value in updates.items():
        os.environ[key] = value
    return target


def save_ai_config_to_env(
    provider: str,
    api_key: str,
    model: str,
    env_path: Path | None = None,
) -> Path:
    """Persist AI provider, API key, and model selection into the .env file."""
    clean_provider = provider.strip().lower() if provider.strip().lower() in {"groq", "gemini"} else "groq"
    clean_key = api_key.strip()
    if clean_provider == "groq":
        updates = {
            "AI_PROVIDER": "groq",
            "GROQ_API_KEY": clean_key,
            "GROQ_MODEL": model.strip() or "llama-3.3-70b-versatile",
        }
    else:
        updates = {
            "AI_PROVIDER": "gemini",
            "GEMINI_API_KEY": clean_key,
            "GEMINI_MODEL": model.strip() or "gemini-2.5-flash",
        }
    return _upsert_env_vars(updates, env_path=env_path)


def save_gemini_config_to_env(
    api_key: str,
    model: str = "gemini-2.5-flash",
    env_path: Path | None = None,
) -> Path:
    """Persist GEMINI_API_KEY and GEMINI_MODEL into .env while preserving other keys."""
    return _upsert_env_vars(
        {
            "GEMINI_API_KEY": api_key.strip(),
            "GEMINI_MODEL": model.strip() or "gemini-2.5-flash",
        },
        env_path=env_path,
    )
