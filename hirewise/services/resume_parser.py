"""Resume text extraction, contact metadata parsing, and file ingestion."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pdfplumber
from docx import Document

from hirewise.config import get_settings
from hirewise.database import add_candidate

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_PATTERN = re.compile(
    r"(?:\+?\d{1,3}[\s\-.]?)?(?:\(?\d{3,5}\)?[\s\-.]?)?\d{3,5}[\s\-.]?\d{4,5}"
)
IGNORED_NAME_HEADERS = {
    "resume",
    "curriculum vitae",
    "cv",
    "bio data",
    "biodata",
    "profile",
    "summary",
    "objective",
    "skills",
    "experience",
    "education",
}
NON_NAME_KEYWORDS = {
    "engineer",
    "developer",
    "designer",
    "experienced",
    "mechanical",
    "software",
    "fresher",
    "graduate",
    "specialist",
    "analyst",
    "manager",
    "intern",
    "cad",
    "summary",
    "objective",
}
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def extract_text_from_pdf(file_path: Path) -> str:
    """Extract clean text from all pages of a PDF resume."""
    pages_text: list[str] = []
    with pdfplumber.open(str(file_path)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages_text.append(page_text.strip())

    combined = "\n\n".join(pages_text).strip()
    if not combined:
        raise ValueError(
            f"No readable text found in '{file_path.name}'. "
            "If this is a scanned image PDF, please upload a text-based PDF or DOCX."
        )
    return combined


def extract_text_from_docx(file_path: Path) -> str:
    """Extract text from paragraphs and tables inside a DOCX resume."""
    doc = Document(str(file_path))
    parts: list[str] = []

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    combined = "\n".join(parts).strip()
    if not combined:
        raise ValueError(f"No readable text found in '{file_path.name}'.")
    return combined


def extract_text(file_path: Path) -> str:
    """Extract text from a supported resume file (.pdf, .docx, or .txt)."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    if ext == ".docx":
        return extract_text_from_docx(file_path)
    if ext == ".txt":
        text = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not text:
            raise ValueError(f"File '{file_path.name}' is empty.")
        return text
    raise ValueError(
        f"Unsupported file type '{ext}'. Supported types: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def _name_from_filename(filename: str) -> str:
    """Derive a readable fallback candidate name from a resume filename."""
    stem = Path(filename).stem
    cleaned = re.sub(r"[_\-]+", " ", stem)
    cleaned = re.sub(r"\b(resume|cv|final|updated|mechanical|software|strong|mid|mismatch)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.title() if cleaned else "Unnamed Candidate"


def extract_contact_info(text: str, filename: str = "") -> dict[str, str]:
    """Extract candidate full name, email, and phone number from resume text."""
    email_match = EMAIL_PATTERN.search(text)
    email = email_match.group(0) if email_match else ""

    phone = ""
    for match in PHONE_PATTERN.finditer(text):
        candidate_phone = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate_phone)
        # Require 10 to 13 digits to avoid matching years like 2022-2026
        if 10 <= len(digits) <= 13:
            phone = candidate_phone
            break

    full_name = ""
    for raw_line in text.splitlines()[:10]:
        line = re.sub(r"\s+", " ", raw_line).strip(" |:-•")
        if not line:
            continue
        lower = line.lower()
        if lower in IGNORED_NAME_HEADERS:
            continue
        if "@" in line or "http" in lower or "linkedin" in lower or "github" in lower:
            continue
        if any(char.isdigit() for char in line):
            continue
        words = line.split()
        if any(w.lower().strip(".,") in NON_NAME_KEYWORDS for w in words):
            continue
        if 1 <= len(words) <= 4 and all(re.match(r"^[A-Za-z.\-']+$", w) for w in words):
            full_name = line.title() if line.isupper() else line
            break

    if not full_name and filename:
        full_name = _name_from_filename(filename)

    return {
        "full_name": full_name or "Unnamed Candidate",
        "email": email,
        "phone": phone,
    }


def sanitize_filename(filename: str) -> str:
    """Keep filename safe for local Windows/POSIX filesystem storage."""
    base = Path(filename).name
    safe = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return safe or "resume.pdf"


def save_uploaded_resume(
    job_id: int,
    filename: str,
    file_bytes: bytes,
    uploads_dir: Path | None = None,
) -> Path:
    """Persist uploaded resume bytes inside a job-specific uploads directory."""
    root = uploads_dir or get_settings().uploads_dir
    job_dir = root / f"job_{job_id}"
    job_dir.mkdir(parents=True, exist_ok=True)

    safe_name = sanitize_filename(filename)
    target = job_dir / safe_name
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        target = job_dir / f"{target.stem}_{stamp}{target.suffix}"

    target.write_bytes(file_bytes)
    return target


def ingest_resume_file(
    job_id: int,
    filename: str,
    file_bytes: bytes,
    db_path: Path | None = None,
    uploads_dir: Path | None = None,
) -> dict[str, Any]:
    """Save a resume file, extract text + contact details, and register it in SQLite."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported format '{ext}' for '{filename}'. Upload PDF, DOCX, or TXT."
        )

    saved_path = save_uploaded_resume(job_id, filename, file_bytes, uploads_dir=uploads_dir)
    try:
        text = extract_text(saved_path)
    except Exception:
        saved_path.unlink(missing_ok=True)
        raise

    contact = extract_contact_info(text, filename=filename)
    candidate_id = add_candidate(
        job_id=job_id,
        full_name=contact["full_name"],
        email=contact["email"],
        phone=contact["phone"],
        filename=saved_path.name,
        file_path=str(saved_path),
        extracted_text=text,
        db_path=db_path,
    )
    return {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "full_name": contact["full_name"],
        "email": contact["email"],
        "phone": contact["phone"],
        "filename": saved_path.name,
        "char_count": len(text),
    }
