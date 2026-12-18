"""AI-powered candidate screening with Gemini structured output and offline fallback."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from hirewise.config import get_settings
from hirewise.database import get_job, list_candidates_for_job, save_screening


class ScreeningOutput(BaseModel):
    """Structured schema enforced for both Gemini AI and offline screening."""

    overall_score: float = Field(ge=0, le=100)
    skills_score: float = Field(ge=0, le=100)
    experience_score: float = Field(ge=0, le=100)
    education_score: float = Field(ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    recommendation: Literal["Shortlist", "Hold", "Reject"]
    ai_summary: str


def _parse_skill_list(raw_skills: str) -> list[str]:
    """Split comma/newline-separated skill strings into clean unique items."""
    parts = [s.strip() for s in re.split(r"[,;\n]+", raw_skills) if s.strip()]
    seen: set[str] = set()
    unique: list[str] = []
    for part in parts:
        key = part.lower()
        if key not in seen:
            seen.add(key)
            unique.append(part)
    return unique


def _skill_in_text(skill: str, text_lower: str) -> bool:
    """Check whether a skill or its parenthetical acronym/base term appears in text."""
    skill_lower = skill.lower().strip()
    if not skill_lower:
        return False

    # Check exact substring with safe boundaries for short terms
    if len(skill_lower) <= 4:
        pattern = r"(?<![a-z0-9])" + re.escape(skill_lower) + r"(?![a-z0-9])"
        if re.search(pattern, text_lower):
            return True
    elif skill_lower in text_lower:
        return True

    # Handle multi-word phrases like "LLM APIs" or "ANSYS Workbench (FEA)"
    tokens = [t for t in re.split(r"[\s/()]+", skill_lower) if len(t) >= 3 and t not in {"apis", "and", "for"}]
    if len(tokens) >= 2 and all(
        re.search(r"(?<![a-z0-9])" + re.escape(tok) + r"(?![a-z0-9])", text_lower)
        for tok in tokens
    ):
        return True

    return False


def _estimate_experience_years(text: str) -> float:
    """Estimate years of work experience mentioned in resume text."""
    years_found: list[float] = []
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b", text, flags=re.IGNORECASE):
        val = float(match.group(1))
        if 0 <= val <= 40:
            years_found.append(val)

    for match in re.finditer(r"(\d+)\s+months?\b", text, flags=re.IGNORECASE):
        months = int(match.group(1))
        if 1 <= months <= 60:
            years_found.append(round(months / 12.0, 2))

    if years_found:
        return max(years_found)

    # Fallback: check explicit experience date ranges excluding education lines
    current_year = datetime.now().year
    edu_keywords = ("b.tech", "b.e.", "b.des", "m.tech", "university", "college", "cgpa", "education")
    total = 0.0
    for line in text.splitlines():
        lower = line.lower()
        if any(k in lower for k in edu_keywords):
            continue
        m = re.search(r"(20\d{2})\s*[-–]\s*(20\d{2}|present|current)", lower)
        if m:
            start = int(m.group(1))
            end = current_year if m.group(2) in {"present", "current"} else int(m.group(2))
            if 2000 <= start <= end <= current_year + 1:
                total += max(0.5, float(end - start))
    return round(min(total, 20.0), 1)


def _evaluate_education(text_lower: str, job: dict[str, Any]) -> float:
    """Score educational qualification and domain alignment (0-100)."""
    score = 45.0
    if any(deg in text_lower for deg in ("m.tech", "m.e.", "master", "m.sc", "phd")):
        score = 88.0
    elif any(deg in text_lower for deg in ("b.tech", "b.e.", "bachelor", "b.sc", "b.des")):
        score = 78.0
    elif "diploma" in text_lower:
        score = 65.0

    dept = str(job.get("department", "")).lower()
    title = str(job.get("title", "")).lower()
    if "mechanical" in dept or "mechanical" in title:
        if "mechanical" in text_lower or "production" in text_lower or "automotive" in text_lower:
            score = min(100.0, score + 17.0)
        elif any(other in text_lower for other in ("civil engineering", "visual communication", "b.des")):
            score = max(35.0, score - 25.0)
    elif "software" in dept or "python" in title or "ai" in title:
        if any(cs in text_lower for cs in ("computer science", "information technology", "artificial intelligence", "data science")):
            score = min(100.0, score + 17.0)
        elif any(adj in text_lower for adj in ("electronics", "electrical", "mechanical")):
            score = min(100.0, score + 5.0)
        elif "visual communication" in text_lower or "b.des" in text_lower:
            score = max(35.0, score - 25.0)

    return round(score, 1)


def score_candidate_offline(resume_text: str, job: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a candidate deterministically using skill, experience, and education matching."""
    text_lower = resume_text.lower()
    required = _parse_skill_list(str(job.get("required_skills", "")))
    preferred = _parse_skill_list(str(job.get("preferred_skills", "")))

    matched_req = [s for s in required if _skill_in_text(s, text_lower)]
    missing_req = [s for s in required if s not in matched_req]
    matched_pref = [s for s in preferred if _skill_in_text(s, text_lower)]

    req_ratio = (len(matched_req) / len(required)) if required else 1.0
    pref_ratio = (len(matched_pref) / len(preferred)) if preferred else 0.0

    if preferred:
        skills_score = round((req_ratio * 82.0) + (pref_ratio * 18.0), 1)
    else:
        skills_score = round(req_ratio * 100.0, 1)

    min_exp = float(job.get("min_experience_years", 0) or 0)
    est_exp = _estimate_experience_years(resume_text)
    if min_exp <= 0:
        experience_score = 85.0 if est_exp > 0 else 70.0
    elif est_exp >= min_exp:
        bonus = min(15.0, (est_exp - min_exp) * 5.0)
        experience_score = round(min(100.0, 82.0 + bonus), 1)
    elif est_exp > 0:
        experience_score = round(max(35.0, (est_exp / min_exp) * 75.0), 1)
    else:
        experience_score = 30.0

    education_score = _evaluate_education(text_lower, job)

    overall_score = round(
        0.58 * skills_score + 0.24 * experience_score + 0.18 * education_score, 1
    )

    if overall_score >= 72.0:
        recommendation: Literal["Shortlist", "Hold", "Reject"] = "Shortlist"
    elif overall_score >= 45.0:
        recommendation = "Hold"
    else:
        recommendation = "Reject"

    matched_all = matched_req + [s for s in matched_pref if s not in matched_req]
    strengths: list[str] = []
    if matched_req:
        strengths.append(f"Matches {len(matched_req)}/{len(required)} required skills: {', '.join(matched_req[:5])}.")
    if matched_pref:
        strengths.append(f"Has preferred skills: {', '.join(matched_pref[:4])}.")
    if est_exp >= min_exp and est_exp > 0:
        strengths.append(f"Meets experience requirement (~{est_exp} yrs vs {min_exp} yrs required).")

    red_flags: list[str] = []
    if missing_req:
        red_flags.append(f"Missing required skills: {', '.join(missing_req[:5])}.")
    if est_exp < min_exp:
        red_flags.append(f"Estimated experience (~{est_exp} yrs) is below minimum ({min_exp} yrs).")
    if education_score < 55.0:
        red_flags.append("Educational background appears outside the target engineering/technical domain.")

    summary = (
        f"Candidate scored {overall_score}/100 ({recommendation}) using Offline Keyword Engine. "
        f"Matched {len(matched_req)} of {len(required)} required skills with ~{est_exp} years estimated experience."
    )

    validated = ScreeningOutput(
        overall_score=overall_score,
        skills_score=skills_score,
        experience_score=experience_score,
        education_score=education_score,
        matched_skills=matched_all,
        missing_skills=missing_req,
        strengths=strengths or ["Resume parsed cleanly with general academic background."],
        red_flags=red_flags or ["No major gaps detected against baseline job criteria."],
        recommendation=recommendation,
        ai_summary=summary,
    )
    data = validated.model_dump()
    data["scoring_mode"] = "Offline Keyword Engine"
    return data


def _build_screening_prompt(resume_text: str, job: dict[str, Any]) -> str:
    """Build a shared, bias-free candidate evaluation prompt for LLM providers."""
    return f"""
You are an objective, bias-free technical recruiter evaluating a candidate resume against a job opening.
Ignore demographic attributes (name, gender, age, location) and evaluate strictly on skills, experience, projects, and education.

JOB OPENING:
- Title: {job.get('title')}
- Department: {job.get('department')}
- Minimum Experience (years): {job.get('min_experience_years')}
- Required Skills: {job.get('required_skills')}
- Preferred Skills: {job.get('preferred_skills')}
- Description: {job.get('description')}

CANDIDATE RESUME:
{resume_text[:12000]}

Return ONLY a valid JSON object with these exact keys:
{{
  "overall_score": <number 0-100>,
  "skills_score": <number 0-100>,
  "experience_score": <number 0-100>,
  "education_score": <number 0-100>,
  "matched_skills": [<strings>],
  "missing_skills": [<strings>],
  "strengths": [<strings>],
  "red_flags": [<strings>],
  "recommendation": "Shortlist" | "Hold" | "Reject",
  "ai_summary": "<2-3 clear sentences explaining the score and fit>"
}}

Rules:
- recommendation must be "Shortlist" (>=72 overall), "Hold" (45-71), or "Reject" (<45).
- matched_skills and missing_skills must reference the job's required/preferred skills accurately.
""".strip()


def score_candidate_with_groq(
    resume_text: str,
    job: dict[str, Any],
    api_key: str,
    model_name: str,
) -> dict[str, Any]:
    """Evaluate a candidate against a job using Groq AI JSON mode."""
    from groq import Groq

    client = Groq(api_key=api_key)
    prompt = _build_screening_prompt(resume_text, job)

    response = client.chat.completions.create(
        model=model_name or "llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": "You are a technical recruitment evaluator. Always output valid JSON matching the requested schema.",
            },
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )

    raw_text = (response.choices[0].message.content or "").strip()
    if not raw_text:
        raise ValueError("Empty response returned by Groq API.")

    parsed = json.loads(raw_text)
    validated = ScreeningOutput.model_validate(parsed)
    data = validated.model_dump()
    data["scoring_mode"] = f"Groq AI ({model_name})"
    return data


def score_candidate_with_gemini(
    resume_text: str,
    job: dict[str, Any],
    api_key: str,
    model_name: str,
) -> dict[str, Any]:
    """Evaluate a candidate against a job using Google Gemini structured JSON output."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = _build_screening_prompt(resume_text, job)

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ScreeningOutput,
            temperature=0.2,
        ),
    )

    raw_text = (response.text or "").strip()
    if not raw_text:
        raise ValueError("Empty response returned by Gemini API.")

    parsed = json.loads(raw_text)
    validated = ScreeningOutput.model_validate(parsed)
    data = validated.model_dump()
    data["scoring_mode"] = f"Gemini AI ({model_name})"
    return data


def test_groq_connection(api_key: str, model_name: str = "llama-3.3-70b-versatile") -> tuple[bool, str]:
    """Run a minimal Groq API request to verify that the user's API key works."""
    clean_key = api_key.strip()
    if not clean_key:
        return False, "Please enter a Groq API key first."
    try:
        from groq import Groq

        client = Groq(api_key=clean_key)
        model = model_name.strip() or "llama-3.3-70b-versatile"
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Reply with OK only."}],
            max_tokens=10,
            temperature=0.0,
        )
        reply = (response.choices[0].message.content or "").strip()
        return True, f"Connected successfully to Groq ({model}) — reply: {reply or 'OK'}"
    except Exception as exc:
        return False, f"Groq connection failed: {exc}"


def test_gemini_connection(api_key: str, model_name: str = "gemini-2.5-flash") -> tuple[bool, str]:
    """Run a minimal Gemini API request to verify that the user's API key works."""
    clean_key = api_key.strip()
    if not clean_key:
        return False, "Please enter a Gemini API key first."
    try:
        from google import genai

        client = genai.Client(api_key=clean_key)
        response = client.models.generate_content(
            model=model_name.strip() or "gemini-2.5-flash",
            contents="Reply with OK only.",
        )
        reply = (response.text or "").strip()
        return True, f"Connected successfully to Gemini ({model_name}) — reply: {reply or 'OK'}"
    except Exception as exc:
        return False, f"Gemini connection failed: {exc}"


def test_ai_connection(provider: str, api_key: str, model_name: str = "") -> tuple[bool, str]:
    """Verify connectivity for the selected AI provider ('groq' or 'gemini')."""
    if provider.strip().lower() == "gemini":
        return test_gemini_connection(api_key, model_name or "gemini-2.5-flash")
    return test_groq_connection(api_key, model_name or "llama-3.3-70b-versatile")


def _resolve_provider_and_key(
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str, str]:
    """Resolve active AI provider, API key, and model from overrides or .env settings."""
    settings = get_settings()
    provider = (provider_override or settings.ai_provider or "groq").strip().lower()
    override_key = (api_key_override or "").strip()

    if provider == "auto":
        if settings.groq_api_key:
            provider = "groq"
        elif settings.gemini_api_key:
            provider = "gemini"
        else:
            provider = "groq"

    if provider == "gemini":
        key = override_key or settings.gemini_api_key
        model = (model_override or "").strip() or settings.gemini_model
        return "gemini", key, model

    key = override_key or settings.groq_api_key
    model = (model_override or "").strip() or settings.groq_model
    return "groq", key, model


def screen_candidate(
    candidate: dict[str, Any],
    job: dict[str, Any],
    prefer_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
    provider_override: str | None = None,
) -> dict[str, Any]:
    """Screen a single candidate using Groq/Gemini AI if configured, else offline fallback."""
    provider, effective_key, effective_model = _resolve_provider_and_key(
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
    )

    if prefer_ai and effective_key:
        try:
            if provider == "gemini":
                return score_candidate_with_gemini(
                    resume_text=candidate["extracted_text"],
                    job=job,
                    api_key=effective_key,
                    model_name=effective_model,
                )
            return score_candidate_with_groq(
                resume_text=candidate["extracted_text"],
                job=job,
                api_key=effective_key,
                model_name=effective_model,
            )
        except Exception as exc:
            fallback = score_candidate_offline(candidate["extracted_text"], job)
            fallback["ai_summary"] += f" ({provider.title()} fallback triggered: {exc})"
            return fallback

    return score_candidate_offline(candidate["extracted_text"], job)


def screen_job_candidates(
    job_id: int,
    force_rescreen: bool = False,
    prefer_ai: bool = True,
    db_path: Path | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    provider_override: str | None = None,
) -> list[dict[str, Any]]:
    """Screen all unscreened (or all, if force_rescreen) candidates for a given job."""
    job = get_job(job_id, db_path=db_path)
    if not job:
        raise ValueError(f"Job ID {job_id} not found.")

    candidates = list_candidates_for_job(job_id, db_path=db_path)
    screened_results: list[dict[str, Any]] = []

    for candidate in candidates:
        if candidate.get("screening_id") is not None and not force_rescreen:
            continue
        result = screen_candidate(
            candidate,
            job,
            prefer_ai=prefer_ai,
            api_key_override=api_key_override,
            model_override=model_override,
            provider_override=provider_override,
        )
        save_screening(candidate["id"], job_id, result, db_path=db_path)
        screened_results.append(
            {
                "candidate_id": candidate["id"],
                "full_name": candidate["full_name"],
                **result,
            }
        )

    return screened_results
