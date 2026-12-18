"""Recruitment automation: AI interview questions, email automation, and CSV export."""

from __future__ import annotations

import csv
import io
import json
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from hirewise.config import get_settings
from hirewise.database import log_email, save_interview_questions, update_hr_decision
from hirewise.services.ai_screener import _resolve_provider_and_key


class QuestionList(BaseModel):
    """Structured list of tailored interview questions."""

    questions: list[str] = Field(min_length=3, max_length=7)


def _offline_interview_questions(candidate: dict[str, Any], job: dict[str, Any]) -> list[str]:
    """Generate 5 tailored technical and behavioral questions without external APIs."""
    matched = candidate.get("matched_skills") or []
    missing = candidate.get("missing_skills") or []
    role = job.get("title", "this role")
    name = candidate.get("full_name", "the candidate")

    q1_skill = matched[0] if matched else job.get("required_skills", "core domain tools").split(",")[0].strip()
    q2_skill = matched[1] if len(matched) > 1 else "engineering problem solving"
    gap_skill = missing[0] if missing else "cross-functional quality standards"

    return [
        f"Walk us through a practical project where you applied {q1_skill} and what measurable outcome you achieved.",
        f"For the {role} role, how have you used {q2_skill} to validate accuracy, safety, or performance under constraints?",
        f"Our role requires familiarity with {gap_skill}. How would you ramp up quickly or relate your existing experience to {gap_skill}?",
        f"Describe a time you discovered a design defect, process bottleneck, or technical bug late in a project—how did you resolve it?",
        f"What motivates {name} to join our {job.get('department', 'engineering')} team, and how do you prioritize tasks when deadlines overlap?",
    ]


def generate_interview_questions(
    candidate: dict[str, Any],
    job: dict[str, Any],
    prefer_ai: bool = True,
    db_path: Path | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    provider_override: str | None = None,
) -> tuple[list[str], str]:
    """Generate 5 tailored interview questions for a candidate and persist them in SQLite."""
    provider, effective_key, effective_model = _resolve_provider_and_key(
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
    )
    mode = "Offline Template Engine"
    questions: list[str] | None = None

    if prefer_ai and effective_key:
        prompt = f"""
Generate 5 concise, high-signal interview questions (3 technical, 1 gap-probing, 1 behavioral)
for the candidate below applying for the role "{job.get('title')}" ({job.get('department')}).

Matched Skills: {', '.join(candidate.get('matched_skills') or [])}
Missing Skills: {', '.join(candidate.get('missing_skills') or [])}
Resume Excerpt:
{str(candidate.get('extracted_text', ''))[:5000]}

Return ONLY a valid JSON object with key "questions" containing a list of 5 strings:
{{"questions": ["...", "...", "...", "...", "..."]}}
""".strip()

        try:
            if provider == "gemini":
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=effective_key)
                response = client.models.generate_content(
                    model=effective_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=QuestionList,
                        temperature=0.3,
                    ),
                )
                raw_json = (response.text or "").strip()
                parsed = QuestionList.model_validate(json.loads(raw_json))
                questions = parsed.questions[:5]
                mode = f"Gemini AI ({effective_model})"
            else:
                from groq import Groq

                client = Groq(api_key=effective_key)
                response = client.chat.completions.create(
                    model=effective_model or "llama-3.3-70b-versatile",
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a technical interviewer. Output valid JSON only.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.3,
                )
                raw_json = (response.choices[0].message.content or "").strip()
                parsed = QuestionList.model_validate(json.loads(raw_json))
                questions = parsed.questions[:5]
                mode = f"Groq AI ({effective_model})"
        except Exception:
            questions = None

    if not questions:
        questions = _offline_interview_questions(candidate, job)

    save_interview_questions(candidate["id"], questions, db_path=db_path)
    return questions, mode


def draft_recruitment_email(
    candidate: dict[str, Any],
    job: dict[str, Any],
    email_type: str,
    interview_slot: str = "Friday at 11:00 AM IST (Online / Campus Panel)",
) -> tuple[str, str]:
    """Build a personalized recruitment email subject and body."""
    name = candidate.get("full_name", "Candidate")
    role = job.get("title", "Open Position")
    dept = job.get("department", "Engineering")

    if email_type == "Shortlist Invite":
        subject = f"Interview Invitation — {role} | HireWise AI Recruitment"
        body = (
            f"Dear {name},\n\n"
            f"Congratulations! After reviewing your application for the {role} ({dept}) position, "
            f"we are pleased to invite you to the technical interview round.\n\n"
            f"Proposed Slot: {interview_slot}\n"
            f"Location / Mode: {job.get('location', 'Online / On-site')}\n\n"
            f"Please reply to confirm your availability.\n\n"
            f"Best regards,\n"
            f"Talent Acquisition Team\n"
            f"HireWise AI"
        )
        return subject, body

    subject = f"Application Update — {role} | HireWise AI Recruitment"
    body = (
        f"Dear {name},\n\n"
        f"Thank you for applying for the {role} ({dept}) position and sharing your profile with us.\n\n"
        f"After careful evaluation, we are moving forward with candidates whose current skill set "
        f"more closely matches our immediate requirements. We will keep your resume in our talent pool "
        f"for future openings.\n\n"
        f"We appreciate your interest and wish you success in your career.\n\n"
        f"Best regards,\n"
        f"Talent Acquisition Team\n"
        f"HireWise AI"
    )
    return subject, body


def send_or_log_email(
    candidate: dict[str, Any],
    job: dict[str, Any],
    recipient_email: str,
    subject: str,
    body: str,
    email_type: str,
    force_demo: bool | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Send an email via SMTP when configured, or record it safely in Demo Log mode."""
    settings = get_settings()
    use_demo = settings.email_demo_mode if force_demo is None else force_demo
    delivery_mode = "Demo Log"
    error_detail = ""

    if not recipient_email.strip():
        raise ValueError("Recipient email address is required.")

    if not use_demo and settings.smtp_user and settings.smtp_app_password:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject.strip()
            msg["From"] = settings.smtp_user
            msg["To"] = recipient_email.strip()
            msg.set_content(body.strip())

            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.starttls()
                server.login(settings.smtp_user, settings.smtp_app_password)
                server.send_message(msg)
            delivery_mode = "SMTP Sent"
        except Exception as exc:
            delivery_mode = "SMTP Failed"
            error_detail = str(exc)

    log_id = log_email(
        candidate_id=candidate["id"],
        job_id=job["id"],
        recipient_email=recipient_email,
        subject=subject,
        body=body,
        email_type=email_type,
        delivery_mode=delivery_mode,
        db_path=db_path,
    )

    if delivery_mode != "SMTP Failed":
        if email_type == "Shortlist Invite":
            update_hr_decision(candidate["id"], "Interview Scheduled", db_path=db_path)
        elif email_type == "Rejection":
            update_hr_decision(candidate["id"], "Rejected", db_path=db_path)

    return {
        "log_id": log_id,
        "delivery_mode": delivery_mode,
        "error": error_detail,
    }


def export_candidates_csv(candidates: list[dict[str, Any]]) -> bytes:
    """Serialize candidate screening results into downloadable UTF-8 CSV bytes."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Rank",
            "Candidate Name",
            "Email",
            "Phone",
            "Filename",
            "Overall Score",
            "Skills Score",
            "Experience Score",
            "Education Score",
            "AI Recommendation",
            "HR Decision",
            "Matched Skills",
            "Missing Skills",
            "AI Summary",
        ]
    )

    for idx, c in enumerate(candidates, start=1):
        writer.writerow(
            [
                idx,
                c.get("full_name", ""),
                c.get("email", ""),
                c.get("phone", ""),
                c.get("filename", ""),
                c.get("overall_score", ""),
                c.get("skills_score", ""),
                c.get("experience_score", ""),
                c.get("education_score", ""),
                c.get("recommendation", "Unscreened"),
                c.get("hr_decision", "Pending"),
                "; ".join(c.get("matched_skills") or []),
                "; ".join(c.get("missing_skills") or []),
                c.get("ai_summary", ""),
            ]
        )

    return buffer.getvalue().encode("utf-8-sig")
