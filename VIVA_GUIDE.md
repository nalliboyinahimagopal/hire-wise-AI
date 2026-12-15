# HireWise AI — Project & Viva Presentation Guide (Mechanical Engineering)

This guide explains how **HireWise AI** works in plain language and prepares your team for faculty review and viva questions.

---

## 1. Problem Statement & Motivation
Recruiters and engineering managers receive hundreds of PDF/Word resumes per job opening. Manual screening is slow, inconsistent, and prone to unconscious bias. **HireWise AI** automates:
1. **Unstructured Resume Ingestion:** Extracts clean text and contact info from PDF and DOCX resumes.
2. **Multi-Factor Candidate Scoring:** Evaluates candidates objectively on **Skills (58%)**, **Experience (24%)**, and **Education/Domain Alignment (18%)** (or via **Google Gemini LLM** semantic evaluation).
3. **Explainable Ranking:** Shows *why* a candidate scored high or low (matched skills, missing skills, strengths, red flags).
4. **Recruitment Workflow Automation:** Generates 5 role-specific interview questions, drafts/logs shortlist & rejection emails, and exports ranked CSV reports.

---

## 2. Live Demo Flow (5-Minute Presentation Script)
1. **Start App:** Run `.\.venv\Scripts\streamlit.exe run app.py`.
2. **Show Domain Versatility:** Point out the preloaded **Junior Mechanical Design Engineer** role (requiring `SolidWorks, AutoCAD, GD&T, FEA, ANSYS, Manufacturing Processes, Sheet Metal Design`) and **Python & AI Backend Developer** role.
3. **Upload & Parse:** Click **Load Sample Resumes** in Tab 1 (loads both PDF and `.docx` resumes).
4. **Screen Candidates:** Click **Run AI Screening** and show the KPI cards update immediately.
5. **Leaderboard & Analytics (Tab 2):** Show **Rohan Deshmukh (92.4)** and **Arjun Mehta (84.4)** ranked at the top for Mechanical Engineering, **Sneha Kulkarni (46.5)** on Hold, and **Vikram Nair (Civil Engineering mismatch, 31.6)** rejected—plus the comparison bar chart.
6. **Explainability & Override (Tab 3):** Inspect `Rohan Deshmukh` vs `Sneha Kulkarni` to show exact missing skills (`GD&T, FEA, ANSYS, Sheet Metal Design`) and HR override controls.
7. **Automation (Tab 4):** Generate 5 interview questions, send/log a Shortlist Invite email in Demo Mode, inspect the Email Activity Log, and download the CSV report.

---

## 3. Top 10 Likely Viva Questions & Answers

1. **Q: Why is a Mechanical Engineering team building an AI recruitment system?**
   **A:** Core engineering hiring suffers heavily from generic keyword filters that misunderstand tools like `GD&T`, `FEA`, `ANSYS`, or `SolidWorks`. Applying AI automation to technical screening connects engineering domain criteria with modern software automation.

2. **Q: How does HireWise AI read PDF and Word resumes?**
   **A:** It uses `pdfplumber` for text-based PDFs and `python-docx` (reading both paragraphs and tables) for `.docx` files, then applies regular expressions (`re`) to extract email, phone numbers, and candidate names.

3. **Q: What happens if there is no internet or the Gemini API quota runs out during a demo?**
   **A:** HireWise AI includes an automatic **Offline Keyword & Heuristic Engine** fallback (`score_candidate_offline`). It evaluates required skills, preferred skills, experience years, and degree alignment locally with zero external dependencies.

4. **Q: How does the Gemini AI integration ensure consistent outputs instead of random paragraphs?**
   **A:** We use `google-genai` **Structured Outputs** (`response_mime_type="application/json"` with a Pydantic `ScreeningOutput` schema), guaranteeing valid numeric scores, skill lists, and a standardized `Shortlist / Hold / Reject` recommendation.

5. **Q: How do you reduce bias in AI resume screening?**
   **A:** Our Gemini prompt explicitly instructs the model to ignore demographic attributes (name, gender, age, location) and score strictly on skills, projects, experience, and education. Every score is also paired with transparent matched/missing skills so a human recruiter always makes the final override decision.

6. **Q: What database did you use and why?**
   **A:** **SQLite** (`data/hirewise.db`) with four normalized relational tables (`jobs`, `candidates`, `screenings`, `email_logs`) and foreign keys enabled. It requires zero server setup and is portable across machines.

7. **Q: Why did you choose Streamlit for the frontend?**
   **A:** Streamlit lets us build an interactive data-driven web application—complete with file uploaders, charts, KPI metrics, and CSV downloads—purely in Python without needing a separate Node.js frontend build pipeline.

8. **Q: Can the system handle scanned image-only PDFs?**
   **A:** Currently, `pdfplumber` requires text-based PDFs and raises a clear message if a PDF contains only images. Adding OCR (such as Tesseract or multimodal Gemini PDF vision) is a direct future enhancement.

9. **Q: How are automated emails handled safely during testing?**
   **A:** Email automation defaults to **Demo Log Mode**, which records full email drafts and timestamps in SQLite (`email_logs`) without spamming real inboxes. Switching `EMAIL_DEMO_MODE=false` with Gmail SMTP credentials enables live delivery.

10. **Q: How did you verify that all features work reliably?**
    **A:** We wrote an automated `pytest` test suite (`tests/test_hirewise.py`) covering database seeding, PDF/DOCX parsing, error handling on unsupported files, Mechanical & IT ranking accuracy, interview question generation, email logging, and CSV export.
