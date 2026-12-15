"""SQLite database initialization and CRUD operations for HireWise AI."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from hirewise.config import get_settings


def _utc_now() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _resolve_db_path(db_path: Path | None = None) -> Path:
    """Resolve database path and guarantee parent directory exists."""
    path = db_path or get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys and Row factory enabled."""
    conn = sqlite3.connect(str(_resolve_db_path(db_path)))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Create all required SQLite tables if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                department TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT 'On-site / Hybrid',
                min_experience_years REAL NOT NULL DEFAULT 0,
                required_skills TEXT NOT NULL,
                preferred_skills TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS screenings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER NOT NULL UNIQUE,
                job_id INTEGER NOT NULL,
                overall_score REAL NOT NULL,
                skills_score REAL NOT NULL,
                experience_score REAL NOT NULL,
                education_score REAL NOT NULL,
                matched_skills TEXT NOT NULL,
                missing_skills TEXT NOT NULL,
                strengths TEXT NOT NULL,
                red_flags TEXT NOT NULL,
                recommendation TEXT NOT NULL,
                hr_decision TEXT NOT NULL DEFAULT 'Pending',
                ai_summary TEXT NOT NULL,
                interview_questions TEXT NOT NULL DEFAULT '[]',
                scoring_mode TEXT NOT NULL,
                screened_at TEXT NOT NULL,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id) ON DELETE CASCADE,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS email_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER NOT NULL,
                job_id INTEGER NOT NULL,
                recipient_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                email_type TEXT NOT NULL,
                delivery_mode TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id) ON DELETE CASCADE,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );
            """
        )


def seed_default_jobs(db_path: Path | None = None) -> int:
    """Insert starter Mechanical and Software job openings if the jobs table is empty."""
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        if count > 0:
            return 0

        starter_jobs = [
            {
                "title": "Junior Mechanical Design Engineer",
                "department": "Mechanical Engineering",
                "location": "Pune / On-site",
                "min_experience_years": 1.0,
                "required_skills": "SolidWorks, AutoCAD, GD&T, FEA, ANSYS, Manufacturing Processes, Sheet Metal Design",
                "preferred_skills": "CATIA, CNC Machining, DFMEA, Thermal Analysis, Python",
                "description": (
                    "Looking for a Mechanical Design Engineer to design 3D CAD assemblies, "
                    "perform structural FEA simulations in ANSYS, apply GD&T tolerances on "
                    "production drawings, and collaborate with manufacturing teams for CNC "
                    "and sheet-metal fabrication."
                ),
            },
            {
                "title": "Python & AI Backend Developer",
                "department": "Software & AI",
                "location": "Bengaluru / Hybrid",
                "min_experience_years": 1.0,
                "required_skills": "Python, FastAPI, SQL, REST APIs, Git, Machine Learning, LLM APIs",
                "preferred_skills": "Streamlit, Docker, PostgreSQL, NLP, Unit Testing",
                "description": (
                    "Seeking a Python & AI Developer to build scalable backend APIs, integrate "
                    "LLM workflows, design relational SQL schemas, and automate data pipelines "
                    "with clean tested code."
                ),
            },
        ]

        now = _utc_now()
        for job in starter_jobs:
            conn.execute(
                """
                INSERT INTO jobs (
                    title, department, location, min_experience_years,
                    required_skills, preferred_skills, description, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', ?)
                """,
                (
                    job["title"],
                    job["department"],
                    job["location"],
                    job["min_experience_years"],
                    job["required_skills"],
                    job["preferred_skills"],
                    job["description"],
                    now,
                ),
            )
        return len(starter_jobs)


def create_job(
    title: str,
    department: str,
    required_skills: str,
    description: str,
    min_experience_years: float = 0.0,
    preferred_skills: str = "",
    location: str = "On-site / Hybrid",
    db_path: Path | None = None,
) -> int:
    """Create a new job opening and return its row ID."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO jobs (
                title, department, location, min_experience_years,
                required_skills, preferred_skills, description, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', ?)
            """,
            (
                title.strip(),
                department.strip(),
                location.strip(),
                float(min_experience_years),
                required_skills.strip(),
                preferred_skills.strip(),
                description.strip(),
                _utc_now(),
            ),
        )
        return int(cursor.lastrowid)


def list_jobs(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return all job openings ordered newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]


def get_job(job_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Return a single job opening by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def add_candidate(
    job_id: int,
    full_name: str,
    email: str,
    phone: str,
    filename: str,
    file_path: str,
    extracted_text: str,
    db_path: Path | None = None,
) -> int:
    """Insert a parsed candidate resume linked to a job and return its ID."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO candidates (
                job_id, full_name, email, phone, filename, file_path, extracted_text, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                full_name.strip() or "Unnamed Candidate",
                email.strip(),
                phone.strip(),
                filename,
                file_path,
                extracted_text,
                _utc_now(),
            ),
        )
        return int(cursor.lastrowid)


def list_candidates_for_job(job_id: int, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return candidates for a job joined with their latest screening result if available."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                c.*,
                s.id AS screening_id,
                s.overall_score,
                s.skills_score,
                s.experience_score,
                s.education_score,
                s.matched_skills,
                s.missing_skills,
                s.strengths,
                s.red_flags,
                s.recommendation,
                s.hr_decision,
                s.ai_summary,
                s.interview_questions,
                s.scoring_mode,
                s.screened_at
            FROM candidates c
            LEFT JOIN screenings s ON s.candidate_id = c.id
            WHERE c.job_id = ?
            ORDER BY COALESCE(s.overall_score, -1) DESC, c.id DESC
            """,
            (job_id,),
        ).fetchall()

        results: list[dict[str, Any]] = []
        json_fields = (
            "matched_skills",
            "missing_skills",
            "strengths",
            "red_flags",
            "interview_questions",
        )
        for row in rows:
            item = dict(row)
            for field in json_fields:
                raw = item.get(field)
                item[field] = json.loads(raw) if raw else []
            results.append(item)
        return results


def save_screening(
    candidate_id: int,
    job_id: int,
    result: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    """Insert or update a candidate screening result."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO screenings (
                candidate_id, job_id, overall_score, skills_score,
                experience_score, education_score, matched_skills, missing_skills,
                strengths, red_flags, recommendation, hr_decision,
                ai_summary, interview_questions, scoring_mode, screened_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(candidate_id) DO UPDATE SET
                overall_score = excluded.overall_score,
                skills_score = excluded.skills_score,
                experience_score = excluded.experience_score,
                education_score = excluded.education_score,
                matched_skills = excluded.matched_skills,
                missing_skills = excluded.missing_skills,
                strengths = excluded.strengths,
                red_flags = excluded.red_flags,
                recommendation = excluded.recommendation,
                ai_summary = excluded.ai_summary,
                scoring_mode = excluded.scoring_mode,
                screened_at = excluded.screened_at
            """,
            (
                candidate_id,
                job_id,
                float(result.get("overall_score", 0)),
                float(result.get("skills_score", 0)),
                float(result.get("experience_score", 0)),
                float(result.get("education_score", 0)),
                json.dumps(result.get("matched_skills", [])),
                json.dumps(result.get("missing_skills", [])),
                json.dumps(result.get("strengths", [])),
                json.dumps(result.get("red_flags", [])),
                result.get("recommendation", "Hold"),
                result.get("hr_decision", "Pending"),
                result.get("ai_summary", ""),
                json.dumps(result.get("interview_questions", [])),
                result.get("scoring_mode", "Offline Keyword Engine"),
                _utc_now(),
            ),
        )


def update_hr_decision(candidate_id: int, decision: str, db_path: Path | None = None) -> None:
    """Update the recruiter's manual decision for a screened candidate."""
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE screenings SET hr_decision = ? WHERE candidate_id = ?",
            (decision, candidate_id),
        )


def save_interview_questions(
    candidate_id: int, questions: list[str], db_path: Path | None = None
) -> None:
    """Persist generated interview questions for a screened candidate."""
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE screenings SET interview_questions = ? WHERE candidate_id = ?",
            (json.dumps(questions), candidate_id),
        )


def log_email(
    candidate_id: int,
    job_id: int,
    recipient_email: str,
    subject: str,
    body: str,
    email_type: str,
    delivery_mode: str,
    db_path: Path | None = None,
) -> int:
    """Record an automated recruitment email in email_logs."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO email_logs (
                candidate_id, job_id, recipient_email, subject, body,
                email_type, delivery_mode, sent_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                candidate_id,
                job_id,
                recipient_email.strip(),
                subject.strip(),
                body.strip(),
                email_type,
                delivery_mode,
                _utc_now(),
            ),
        )
        return int(cursor.lastrowid)


def list_email_logs(job_id: int | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return email activity logs, optionally filtered by job_id."""
    with get_connection(db_path) as conn:
        if job_id is not None:
            rows = conn.execute(
                """
                SELECT e.*, c.full_name, j.title AS job_title
                FROM email_logs e
                JOIN candidates c ON c.id = e.candidate_id
                JOIN jobs j ON j.id = e.job_id
                WHERE e.job_id = ?
                ORDER BY e.id DESC
                """,
                (job_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT e.*, c.full_name, j.title AS job_title
                FROM email_logs e
                JOIN candidates c ON c.id = e.candidate_id
                JOIN jobs j ON j.id = e.job_id
                ORDER BY e.id DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]
