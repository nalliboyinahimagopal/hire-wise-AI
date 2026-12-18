# HireWise AI – Intelligent Candidate Screening and Recruitment Automation System

An end-to-end AI recruitment dashboard built with **Python**, **Streamlit**, **SQLite**, and **Google Gemini AI** (with a built-in **Offline Keyword & Heuristic Engine** fallback) to automate resume parsing, candidate ranking, skill-gap explainability, interview question generation, and recruitment email workflows across both **Mechanical Engineering** and **Software/AI** roles.

---

## System Architecture

```mermaid
flowchart TD
    HR["Recruiter / HR User (Streamlit UI)"] --> UI["app.py (Upload, Leaderboard, Deep Dive, Automation)"]
    UI --> Parser["resume_parser.py (PDF / DOCX / TXT Extraction)"]
    Parser --> DB[("SQLite Database: data/hirewise.db")]
    UI --> Screener["ai_screener.py (Scoring & Explainability)"]
    Screener -->|"GEMINI_API_KEY set"| Gemini["Google Gemini API (Structured JSON)"]
    Screener -->|"Offline / No Key Fallback"| Offline["Weighted Keyword + Experience + Education Engine"]
    Gemini --> DB
    Offline --> DB
    UI --> Auto["automation_service.py"]
    Auto --> QGen["5 Tailored Interview Questions"]
    Auto --> Email["Demo Log / Gmail SMTP Email Sender"]
    Auto --> CSV["Ranked Shortlist CSV Export"]
    QGen --> DB
    Email --> DB
```

---

## Project Structure

```text
c:\NANI YADAV\
├── app.py                              # Main Streamlit 4-tab dashboard
├── requirements.txt                    # Python dependencies
├── .env                                # Local environment variables (API key, SMTP)
├── .env.example                        # Template environment file
├── hirewise/
│   ├── config.py                       # Settings & .env loader
│   ├── database.py                     # SQLite schema, CRUD, and starter job seeding
│   └── services/
│       ├── resume_parser.py            # PDF (pdfplumber) & DOCX (python-docx) extraction
│       ├── ai_screener.py              # Gemini AI + Offline fallback screening engine
│       └── automation_service.py       # Interview questions, email automation, CSV export
├── sample_data/
│   ├── generate_samples.py             # Generates 7 sample Mechanical & IT resumes
│   └── resumes/                        # Sample PDF & DOCX resumes
├── tests/
│   └── test_hirewise.py                # Automated pytest test suite
├── data/                               # SQLite database (hirewise.db)
└── uploads/                            # Uploaded candidate resumes
```

---

## Quick Start (Windows PowerShell)

### 1. Run the Application
From inside `c:\NANI YADAV`:

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

Open the URL printed in the terminal (usually `http://localhost:8501`).

### 2. Enable Groq AI (or Gemini AI) — Works Offline Too!
1. Get a free Groq API key from [Groq Console](https://console.groq.com/keys).
2. **Option A (In the Browser UI — Easiest):** Open **🔑 AI API Key Setup (Groq / Gemini)** in the Streamlit sidebar, keep **Groq** selected, paste your key (`gsk_...`), pick a model (e.g., `llama-3.3-70b-versatile`), and click **Test Key** / **Save to `.env`**.
3. **Option B (Externally via `.env`):** Open `.env` and paste your key:
   ```env
   AI_PROVIDER=groq
   GROQ_API_KEY=your_groq_api_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```
   Then click **Reload `.env`** in the sidebar (or refresh the page). If no key is provided, HireWise AI automatically uses its **Offline Keyword Engine**.

### 3. Enable Real Gmail Sending (Optional)
By default, `EMAIL_DEMO_MODE=true` logs every invitation/rejection email safely in SQLite (`Email Activity Log`) without sending real external emails. To send real emails via Gmail:
1. Enable 2-Step Verification on your Gmail account and create an **App Password**.
2. Update `.env`:
   ```env
   SMTP_USER=your_project_email@gmail.com
   SMTP_APP_PASSWORD=your_16_char_app_password
   EMAIL_DEMO_MODE=false
   ```

---

## Running Automated Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Regenerating Sample Resumes

```powershell
.\.venv\Scripts\python.exe sample_data\generate_samples.py
```
