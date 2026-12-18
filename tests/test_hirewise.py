"""Automated unit and integration tests for HireWise AI."""

from __future__ import annotations

from pathlib import Path

import pytest

from hirewise.database import (
    init_db,
    list_candidates_for_job,
    list_email_logs,
    list_jobs,
    seed_default_jobs,
    update_hr_decision,
)
from hirewise.services.ai_screener import screen_job_candidates
from hirewise.services.automation_service import (
    draft_recruitment_email,
    export_candidates_csv,
    generate_interview_questions,
    send_or_log_email,
)
from hirewise.services.resume_parser import extract_contact_info, ingest_resume_file
from sample_data.generate_samples import generate_all


@pytest.fixture()
def isolated_env(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create isolated SQLite DB, uploads directory, and sample resumes per test."""
    db_path = tmp_path / "hirewise_test.db"
    uploads_dir = tmp_path / "uploads"
    samples_dir = tmp_path / "samples"
    init_db(db_path)
    seed_default_jobs(db_path)
    generate_all(samples_dir)
    return db_path, uploads_dir, samples_dir


def test_seed_default_jobs_is_idempotent(isolated_env: tuple[Path, Path, Path]) -> None:
    db_path, _, _ = isolated_env
    assert seed_default_jobs(db_path) == 0
    jobs = list_jobs(db_path)
    titles = {job["title"] for job in jobs}
    assert "Junior Mechanical Design Engineer" in titles
    assert "Python & AI Backend Developer" in titles


def test_resume_ingestion_pdf_and_docx(isolated_env: tuple[Path, Path, Path]) -> None:
    db_path, uploads_dir, samples_dir = isolated_env
    mech_job = next(j for j in list_jobs(db_path) if "Mechanical" in j["title"])

    pdf_file = samples_dir / "Rohan_Deshmukh_Mechanical_Strong.pdf"
    docx_file = samples_dir / "Arjun_Mehta_Mechanical_DOCX.docx"

    res_pdf = ingest_resume_file(
        mech_job["id"], pdf_file.name, pdf_file.read_bytes(), db_path=db_path, uploads_dir=uploads_dir
    )
    res_docx = ingest_resume_file(
        mech_job["id"], docx_file.name, docx_file.read_bytes(), db_path=db_path, uploads_dir=uploads_dir
    )

    assert res_pdf["full_name"] == "Rohan Deshmukh"
    assert res_pdf["email"] == "rohan.deshmukh.mech@example.com"
    assert res_docx["full_name"] == "Arjun Mehta"
    assert res_docx["email"] == "arjun.mehta.cad@example.com"


def test_unsupported_resume_extension_raises(isolated_env: tuple[Path, Path, Path]) -> None:
    db_path, uploads_dir, _ = isolated_env
    mech_job = list_jobs(db_path)[0]
    with pytest.raises(ValueError, match="Unsupported format"):
        ingest_resume_file(
            mech_job["id"], "bad_file.exe", b"binary", db_path=db_path, uploads_dir=uploads_dir
        )


def test_contact_extraction_fallback_from_filename() -> None:
    info = extract_contact_info("Summary\nExperienced CAD Engineer", filename="Priya_Sharma_Resume.pdf")
    assert info["full_name"] == "Priya Sharma"


def test_mechanical_and_it_screening_ranking(isolated_env: tuple[Path, Path, Path]) -> None:
    db_path, uploads_dir, samples_dir = isolated_env
    jobs = {j["title"]: j for j in list_jobs(db_path)}
    mech_job = jobs["Junior Mechanical Design Engineer"]
    it_job = jobs["Python & AI Backend Developer"]

    for fname in (
        "Rohan_Deshmukh_Mechanical_Strong.pdf",
        "Sneha_Kulkarni_Mechanical_Mid.pdf",
        "Vikram_Nair_Civil_Mismatch.pdf",
    ):
        fpath = samples_dir / fname
        ingest_resume_file(mech_job["id"], fname, fpath.read_bytes(), db_path=db_path, uploads_dir=uploads_dir)

    for fname in ("Ananya_Verma_Python_AI_Strong.pdf", "Meera_Patel_Design_Mismatch.pdf"):
        fpath = samples_dir / fname
        ingest_resume_file(it_job["id"], fname, fpath.read_bytes(), db_path=db_path, uploads_dir=uploads_dir)

    screen_job_candidates(mech_job["id"], prefer_ai=False, db_path=db_path)
    mech_ranked = list_candidates_for_job(mech_job["id"], db_path=db_path)
    assert mech_ranked[0]["full_name"] == "Rohan Deshmukh"
    assert mech_ranked[0]["recommendation"] == "Shortlist"
    assert mech_ranked[-1]["full_name"] == "Vikram Nair"
    assert mech_ranked[-1]["recommendation"] == "Reject"

    screen_job_candidates(it_job["id"], prefer_ai=False, db_path=db_path)
    it_ranked = list_candidates_for_job(it_job["id"], db_path=db_path)
    assert it_ranked[0]["full_name"] == "Ananya Verma"
    assert it_ranked[0]["recommendation"] == "Shortlist"
    assert it_ranked[-1]["recommendation"] == "Reject"


def test_automation_questions_email_and_csv(isolated_env: tuple[Path, Path, Path]) -> None:
    db_path, uploads_dir, samples_dir = isolated_env
    mech_job = next(j for j in list_jobs(db_path) if "Mechanical" in j["title"])
    pdf_file = samples_dir / "Rohan_Deshmukh_Mechanical_Strong.pdf"
    ingest_resume_file(
        mech_job["id"], pdf_file.name, pdf_file.read_bytes(), db_path=db_path, uploads_dir=uploads_dir
    )
    screen_job_candidates(mech_job["id"], prefer_ai=False, db_path=db_path)
    cand = list_candidates_for_job(mech_job["id"], db_path=db_path)[0]

    questions, mode = generate_interview_questions(cand, mech_job, prefer_ai=False, db_path=db_path)
    assert len(questions) == 5
    assert mode == "Offline Template Engine"

    subj, body = draft_recruitment_email(cand, mech_job, "Shortlist Invite")
    assert "Interview Invitation" in subj
    result = send_or_log_email(
        cand, mech_job, cand["email"], subj, body, "Shortlist Invite", force_demo=True, db_path=db_path
    )
    assert result["delivery_mode"] == "Demo Log"

    logs = list_email_logs(mech_job["id"], db_path=db_path)
    assert len(logs) == 1
    assert logs[0]["recipient_email"] == "rohan.deshmukh.mech@example.com"

    updated = list_candidates_for_job(mech_job["id"], db_path=db_path)[0]
    assert updated["hr_decision"] == "Interview Scheduled"

    update_hr_decision(cand["id"], "Shortlisted", db_path=db_path)
    csv_text = export_candidates_csv(list_candidates_for_job(mech_job["id"], db_path=db_path)).decode("utf-8-sig")
    assert "Rohan Deshmukh" in csv_text
    assert "Shortlisted" in csv_text


def test_save_ai_config_to_env_preserves_other_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hirewise.config import save_ai_config_to_env
    from hirewise.services.ai_screener import test_ai_connection

    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    env_file = tmp_path / ".env"
    env_file.write_text(
        "AI_PROVIDER=groq\nGROQ_API_KEY=\nSMTP_HOST=smtp.gmail.com\nEMAIL_DEMO_MODE=true\n",
        encoding="utf-8",
    )

    save_ai_config_to_env("groq", "gsk_test_123", "llama-3.3-70b-versatile", env_path=env_file)
    content = env_file.read_text(encoding="utf-8")
    assert "SMTP_HOST=smtp.gmail.com" in content
    assert "EMAIL_DEMO_MODE=true" in content
    assert "AI_PROVIDER=groq" in content
    assert "GROQ_API_KEY=gsk_test_123" in content
    assert "GROQ_MODEL=llama-3.3-70b-versatile" in content

    ok, msg = test_ai_connection("groq", "")
    assert ok is False
    assert "Groq API key" in msg
