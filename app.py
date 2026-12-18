"""HireWise AI — Streamlit Recruiter Dashboard."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

from hirewise.config import get_settings, save_ai_config_to_env
from hirewise.database import (
    create_job,
    init_db,
    list_candidates_for_job,
    list_email_logs,
    list_jobs,
    seed_default_jobs,
    update_hr_decision,
)
from hirewise.services.ai_screener import screen_job_candidates, test_ai_connection
from hirewise.services.automation_service import (
    draft_recruitment_email,
    export_candidates_csv,
    generate_interview_questions,
    send_or_log_email,
)
from hirewise.services.resume_parser import ingest_resume_file

st.set_page_config(
    page_title="HireWise AI — Candidate Screening",
    page_icon="🧠",
    layout="wide",
)

# Ensure database and starter jobs exist on app startup
init_db()
seed_default_jobs()


def _badge_color(label: str) -> str:
    """Return an emoji indicator for recommendation or HR status."""
    mapping = {
        "Shortlist": "🟢 Shortlist",
        "Shortlisted": "🟢 Shortlisted",
        "Interview Scheduled": "🔵 Interview Scheduled",
        "Hold": "🟡 Hold",
        "Pending": "⚪ Pending",
        "Reject": "🔴 Reject",
        "Rejected": "🔴 Rejected",
    }
    return mapping.get(label, label)


def _matching_sample_files(job: dict) -> list[Path]:
    """Pick relevant sample resumes from sample_data/resumes for the active job."""
    sample_dir = get_settings().sample_data_dir / "resumes"
    if not sample_dir.exists():
        return []

    all_files = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in {".pdf", ".docx"})
    dept = str(job.get("department", "")).lower()
    title = str(job.get("title", "")).lower()

    if "mechanical" in dept or "mechanical" in title:
        return [p for p in all_files if "mechanical" in p.name.lower() or "civil" in p.name.lower()]
    if "software" in dept or "python" in title or "ai" in title:
        return [p for p in all_files if "python" in p.name.lower() or "design_mismatch" in p.name.lower()]
    return all_files


def render_sidebar(jobs: list[dict]) -> tuple[dict | None, bool, str, str, str]:
    """Render sidebar navigation, external Groq/Gemini API key setup, and job creation form."""
    settings = get_settings()
    default_provider = "gemini" if settings.ai_provider == "gemini" else "groq"
    if "runtime_ai_provider" not in st.session_state:
        st.session_state["runtime_ai_provider"] = default_provider
    if "runtime_groq_key" not in st.session_state:
        st.session_state["runtime_groq_key"] = settings.groq_api_key
    if "runtime_groq_model" not in st.session_state:
        st.session_state["runtime_groq_model"] = settings.groq_model
    if "runtime_gemini_key" not in st.session_state:
        st.session_state["runtime_gemini_key"] = settings.gemini_api_key
    if "runtime_gemini_model" not in st.session_state:
        st.session_state["runtime_gemini_model"] = settings.gemini_model

    st.sidebar.title("🧠 HireWise AI")
    st.sidebar.caption("Intelligent Candidate Screening & Recruitment Automation")

    active_provider = st.session_state["runtime_ai_provider"]
    active_saved_key = (
        st.session_state["runtime_groq_key"]
        if active_provider == "groq"
        else st.session_state["runtime_gemini_key"]
    )

    with st.sidebar.expander("🔑 AI API Key Setup (Groq / Gemini)", expanded=not bool(active_saved_key)):
        provider_label = st.radio(
            "AI Provider",
            ["Groq", "Gemini"],
            index=0 if active_provider == "groq" else 1,
            horizontal=True,
        )
        provider = provider_label.lower()
        st.session_state["runtime_ai_provider"] = provider

        if provider == "groq":
            st.caption("Paste your Groq key here (or in `.env`) from [Groq Console](https://console.groq.com/keys).")
            saved_key = st.session_state["runtime_groq_key"]
            saved_model = st.session_state["runtime_groq_model"]
            model_choices = [
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
                "meta-llama/llama-4-scout-17b-16e-instruct",
            ]
            placeholder = "gsk_..."
        else:
            st.caption("Paste your Gemini key here (or in `.env`) from [Google AI Studio](https://aistudio.google.com/).")
            saved_key = st.session_state["runtime_gemini_key"]
            saved_model = st.session_state["runtime_gemini_model"]
            model_choices = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]
            placeholder = "AIza..."

        api_key_input = st.text_input(
            f"{provider_label} API Key",
            value=saved_key,
            type="password",
            placeholder=placeholder,
            key=f"sidebar_{provider}_key_input",
        )
        if saved_model and saved_model not in model_choices:
            model_choices.insert(0, saved_model)
        selected_model = st.selectbox(
            f"{provider_label} Model",
            model_choices,
            index=model_choices.index(saved_model) if saved_model in model_choices else 0,
            key=f"sidebar_{provider}_model_select",
        )

        c1, c2 = st.columns(2)
        if c1.button("Apply Key", use_container_width=True):
            if provider == "groq":
                st.session_state["runtime_groq_key"] = api_key_input.strip()
                st.session_state["runtime_groq_model"] = selected_model
            else:
                st.session_state["runtime_gemini_key"] = api_key_input.strip()
                st.session_state["runtime_gemini_model"] = selected_model
            st.success(f"Applied {provider_label} key for this session.")
            st.rerun()

        if c2.button("Save to .env", use_container_width=True):
            save_ai_config_to_env(provider, api_key_input, selected_model)
            if provider == "groq":
                st.session_state["runtime_groq_key"] = api_key_input.strip()
                st.session_state["runtime_groq_model"] = selected_model
            else:
                st.session_state["runtime_gemini_key"] = api_key_input.strip()
                st.session_state["runtime_gemini_model"] = selected_model
            st.success(f"Saved {provider_label} key to .env!")
            st.rerun()

        c3, c4 = st.columns(2)
        if c3.button("Test Key", use_container_width=True):
            ok, msg = test_ai_connection(provider, api_key_input or saved_key, selected_model)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

        if c4.button("Reload .env", use_container_width=True):
            reloaded = get_settings()
            st.session_state["runtime_ai_provider"] = "gemini" if reloaded.ai_provider == "gemini" else "groq"
            st.session_state["runtime_groq_key"] = reloaded.groq_api_key
            st.session_state["runtime_groq_model"] = reloaded.groq_model
            st.session_state["runtime_gemini_key"] = reloaded.gemini_api_key
            st.session_state["runtime_gemini_model"] = reloaded.gemini_model
            st.rerun()

    effective_key = api_key_input.strip() or saved_key
    effective_model = selected_model or saved_model
    if provider == "groq":
        st.session_state["runtime_groq_key"] = effective_key
        st.session_state["runtime_groq_model"] = effective_model
    else:
        st.session_state["runtime_gemini_key"] = effective_key
        st.session_state["runtime_gemini_model"] = effective_model

    if effective_key:
        st.sidebar.success(f"{provider_label} AI Key Ready ({effective_model})")
    else:
        st.sidebar.info(f"No {provider_label} Key — using Offline Keyword Engine")

    prefer_ai = st.sidebar.toggle(
        f"Use {provider_label} AI when key is configured",
        value=bool(effective_key),
    )

    st.sidebar.divider()
    st.sidebar.subheader("Active Job Opening")

    selected_job = None
    if jobs:
        job_labels = {f"{j['title']} ({j['department']})": j for j in jobs}
        chosen_label = st.sidebar.selectbox("Select Role", list(job_labels.keys()))
        selected_job = job_labels[chosen_label]

    with st.sidebar.expander("➕ Create New Job Opening"):
        with st.form("create_job_form", clear_on_submit=True):
            title = st.text_input("Job Title", placeholder="e.g., CAD & FEA Engineer")
            department = st.selectbox(
                "Department",
                ["Mechanical Engineering", "Software & AI", "Manufacturing", "Electronics", "Other"],
            )
            location = st.text_input("Location", value="On-site / Hybrid")
            min_exp = st.number_input("Minimum Experience (Years)", min_value=0.0, max_value=30.0, value=1.0, step=0.5)
            req_skills = st.text_area(
                "Required Skills (comma-separated)",
                placeholder="SolidWorks, AutoCAD, GD&T, ANSYS",
            )
            pref_skills = st.text_input(
                "Preferred Skills (optional)",
                placeholder="CATIA, DFMEA, Python",
            )
            desc = st.text_area("Job Description", height=100)
            submitted = st.form_submit_button("Create Job")

            if submitted:
                if not title.strip() or not req_skills.strip() or not desc.strip():
                    st.error("Please fill in Job Title, Required Skills, and Description.")
                else:
                    create_job(
                        title=title,
                        department=department,
                        required_skills=req_skills,
                        description=desc,
                        min_experience_years=min_exp,
                        preferred_skills=pref_skills,
                        location=location,
                    )
                    st.success(f"Created job: {title}")
                    st.rerun()

    return selected_job, prefer_ai, provider, effective_key, effective_model


def render_kpis(candidates: list[dict]) -> None:
    """Display top-level KPI metrics for the active job."""
    total = len(candidates)
    screened = [c for c in candidates if c.get("screening_id") is not None]
    shortlisted = [
        c
        for c in screened
        if c.get("hr_decision") in {"Shortlisted", "Interview Scheduled"}
        or (c.get("hr_decision") == "Pending" and c.get("recommendation") == "Shortlist")
    ]
    avg_score = (
        round(sum(float(c["overall_score"]) for c in screened) / len(screened), 1)
        if screened
        else 0.0
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Resumes", total)
    col2.metric("Screened", len(screened))
    col3.metric("Shortlisted", len(shortlisted))
    col4.metric("Average Score", f"{avg_score} / 100")


def render_upload_and_screen_tab(
    job: dict,
    candidates: list[dict],
    prefer_ai: bool,
    provider: str,
    api_key: str,
    model_name: str,
) -> None:
    """Render job overview, resume upload, sample data loader, and screening triggers."""
    with st.container(border=True):
        st.subheader(f"{job['title']} — {job['department']}")
        c1, c2 = st.columns([2, 1])
        with c1:
            st.write(job["description"])
        with c2:
            st.markdown(f"**Location:** {job['location']}")
            st.markdown(f"**Min Experience:** {job['min_experience_years']} yrs")
        st.markdown(f"**Required Skills:** `{job['required_skills']}`")
        if job.get("preferred_skills"):
            st.markdown(f"**Preferred Skills:** `{job['preferred_skills']}`")

    col_left, col_right = st.columns([3, 2])
    existing_filenames = {c["filename"] for c in candidates}

    with col_left:
        st.markdown("### 1. Upload Candidate Resumes")
        uploaded_files = st.file_uploader(
            "Drag and drop PDF, DOCX, or TXT resumes",
            type=["pdf", "docx", "txt"],
            accept_multiple_files=True,
        )
        if st.button("Save Uploaded Resumes", type="primary", disabled=not uploaded_files):
            saved_count = 0
            for file in uploaded_files or []:
                try:
                    ingest_resume_file(job["id"], file.name, file.getvalue())
                    saved_count += 1
                except Exception as exc:
                    st.error(f"Failed to parse {file.name}: {exc}")
            if saved_count:
                st.success(f"Parsed and saved {saved_count} resume(s).")
                st.rerun()

    with col_right:
        st.markdown("### 2. Quick Demo & Screening")
        sample_files = _matching_sample_files(job)
        if st.button(
            f"Load Sample Resumes ({len(sample_files)} files)",
            use_container_width=True,
            disabled=not sample_files,
        ):
            added = 0
            for path in sample_files:
                if path.name in existing_filenames:
                    continue
                try:
                    ingest_resume_file(job["id"], path.name, path.read_bytes())
                    added += 1
                except Exception as exc:
                    st.error(f"Error loading {path.name}: {exc}")
            if added:
                st.success(f"Loaded {added} sample resume(s) into this job.")
                st.rerun()
            else:
                st.info("Sample resumes are already loaded for this job.")

        unscreened_count = sum(1 for c in candidates if c.get("screening_id") is None)
        if st.button(
            f"Run AI Screening ({unscreened_count} pending)",
            type="primary",
            use_container_width=True,
            disabled=unscreened_count == 0,
        ):
            with st.spinner("Screening candidate resumes..."):
                results = screen_job_candidates(
                    job["id"],
                    force_rescreen=False,
                    prefer_ai=prefer_ai,
                    api_key_override=api_key,
                    model_override=model_name,
                    provider_override=provider,
                )
            st.success(f"Screened {len(results)} candidate(s)!")
            st.rerun()

        if st.button(
            "Re-Screen All Candidates",
            use_container_width=True,
            disabled=len(candidates) == 0,
        ):
            with st.spinner("Re-screening all candidates..."):
                results = screen_job_candidates(
                    job["id"],
                    force_rescreen=True,
                    prefer_ai=prefer_ai,
                    api_key_override=api_key,
                    model_override=model_name,
                    provider_override=provider,
                )
            st.success(f"Re-screened {len(results)} candidate(s)!")
            st.rerun()


def render_leaderboard_tab(candidates: list[dict]) -> None:
    """Render ranked candidate table, filters, and score comparison chart."""
    screened = [c for c in candidates if c.get("screening_id") is not None]
    if not screened:
        st.info("No screened candidates yet. Upload or load sample resumes and click **Run AI Screening**.")
        return

    f1, f2, f3 = st.columns([1, 1, 2])
    min_score = f1.slider("Minimum Score", 0, 100, 0)
    rec_filter = f2.selectbox("Recommendation", ["All", "Shortlist", "Hold", "Reject"])
    search_query = f3.text_input("Search Name or Skill", placeholder="e.g., SolidWorks, Python, Rohan")

    filtered = []
    for c in screened:
        if float(c["overall_score"]) < min_score:
            continue
        if rec_filter != "All" and c["recommendation"] != rec_filter:
            continue
        if search_query.strip():
            q = search_query.strip().lower()
            haystack = " ".join(
                [
                    c["full_name"],
                    c.get("email", ""),
                    " ".join(c.get("matched_skills", [])),
                    c.get("extracted_text", "")[:500],
                ]
            ).lower()
            if q not in haystack:
                continue
        filtered.append(c)

    if not filtered:
        st.warning("No candidates match the active filters.")
        return

    rows = []
    for rank, c in enumerate(filtered, start=1):
        rows.append(
            {
                "Rank": rank,
                "Candidate": c["full_name"],
                "Email": c["email"] or "—",
                "Overall": round(float(c["overall_score"]), 1),
                "Skills": round(float(c["skills_score"]), 1),
                "Experience": round(float(c["experience_score"]), 1),
                "Education": round(float(c["education_score"]), 1),
                "AI Rec": _badge_color(c["recommendation"]),
                "HR Status": _badge_color(c["hr_decision"]),
                "Engine": c["scoring_mode"],
            }
        )

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("### Score Comparison")
    chart_df = df.set_index("Candidate")[["Overall", "Skills", "Experience", "Education"]]
    st.bar_chart(chart_df)


def render_deep_dive_tab(candidates: list[dict]) -> None:
    """Render detailed explainability report and manual HR override for a candidate."""
    screened = [c for c in candidates if c.get("screening_id") is not None]
    if not screened:
        st.info("Screen at least one candidate to inspect their detailed AI report.")
        return

    label_map = {
        f"{c['full_name']} — {c['overall_score']}/100 ({c['recommendation']})": c
        for c in screened
    }
    selected_label = st.selectbox("Select Candidate to Inspect", list(label_map.keys()))
    cand = label_map[selected_label]

    left, right = st.columns([3, 2])
    with left:
        st.subheader(cand["full_name"])
        st.caption(
            f"Email: {cand['email'] or 'N/A'} | Phone: {cand['phone'] or 'N/A'} | File: {cand['filename']}"
        )

        st.markdown("**Score Breakdown**")
        for title, key in [
            ("Overall Match", "overall_score"),
            ("Skills Match", "skills_score"),
            ("Experience Match", "experience_score"),
            ("Education Alignment", "education_score"),
        ]:
            val = float(cand[key])
            st.write(f"{title}: **{val}/100**")
            st.progress(min(max(int(round(val)), 0), 100))

        st.markdown("**AI Evaluation Summary**")
        st.info(cand["ai_summary"])

        st.markdown("**Key Strengths**")
        for item in cand["strengths"]:
            st.markdown(f"- ✅ {item}")

        st.markdown("**Gaps / Red Flags**")
        for item in cand["red_flags"]:
            st.markdown(f"- ⚠️ {item}")

    with right:
        with st.container(border=True):
            st.markdown("**AI Recommendation:** " + _badge_color(cand["recommendation"]))
            st.markdown("**Current HR Decision:** " + _badge_color(cand["hr_decision"]))
            st.markdown(f"**Scored By:** `{cand['scoring_mode']}`")

            st.markdown("**Recruiter Override**")
            b1, b2 = st.columns(2)
            if b1.button("Shortlist", use_container_width=True):
                update_hr_decision(cand["id"], "Shortlisted")
                st.rerun()
            if b2.button("Reject", use_container_width=True):
                update_hr_decision(cand["id"], "Rejected")
                st.rerun()

            b3, b4 = st.columns(2)
            if b3.button("Put on Hold", use_container_width=True):
                update_hr_decision(cand["id"], "Hold")
                st.rerun()
            if b4.button("Schedule", use_container_width=True):
                update_hr_decision(cand["id"], "Interview Scheduled")
                st.rerun()

        with st.container(border=True):
            st.markdown("**Matched Skills**")
            if cand["matched_skills"]:
                st.success(", ".join(cand["matched_skills"]))
            else:
                st.write("None matched.")

            st.markdown("**Missing Required Skills**")
            if cand["missing_skills"]:
                st.warning(", ".join(cand["missing_skills"]))
            else:
                st.success("All required skills covered!")

    if cand.get("interview_questions"):
        with st.container(border=True):
            st.markdown("**Generated Interview Questions**")
            for idx, q in enumerate(cand["interview_questions"], start=1):
                st.markdown(f"{idx}. {q}")

    with st.expander("📄 View Extracted Resume Text"):
        st.text(cand["extracted_text"])


def render_automation_tab(
    job: dict,
    candidates: list[dict],
    prefer_ai: bool,
    provider: str,
    api_key: str,
    model_name: str,
) -> None:
    """Render interview question generator, automated email sender/log, and CSV export."""
    screened = [c for c in candidates if c.get("screening_id") is not None]
    if not screened:
        st.info("Screen candidates first to unlock interview question generation, email automation, and CSV export.")
        return

    settings = get_settings()

    # 1. CSV Export
    st.markdown("### 1. Export Screening Report")
    slug = re.sub(r"[^a-z0-9]+", "_", job["title"].lower()).strip("_") or "hirewise"
    csv_bytes = export_candidates_csv(candidates)
    st.download_button(
        label="⬇️ Download Ranked Candidate Report (CSV)",
        data=csv_bytes,
        file_name=f"{slug}_candidates_report.csv",
        mime="text/csv",
    )

    st.divider()

    # 2. Interview Question Generator
    st.markdown("### 2. AI Interview Question Generator")
    q_labels = {f"{c['full_name']} ({c['overall_score']}/100 - {c['recommendation']})": c for c in screened}
    q_choice = st.selectbox("Choose Candidate for Interview Questions", list(q_labels.keys()), key="q_cand_select")
    q_cand = q_labels[q_choice]

    if st.button("Generate 5 Tailored Interview Questions", type="primary"):
        with st.spinner("Generating role-specific interview questions..."):
            questions, mode = generate_interview_questions(
                q_cand,
                job,
                prefer_ai=prefer_ai,
                api_key_override=api_key,
                model_override=model_name,
                provider_override=provider,
            )
        st.success(f"Generated {len(questions)} questions using {mode}.")
        st.rerun()

    if q_cand.get("interview_questions"):
        with st.container(border=True):
            for idx, question in enumerate(q_cand["interview_questions"], start=1):
                st.markdown(f"**Q{idx}.** {question}")
    else:
        st.caption("No interview questions saved for this candidate yet.")

    st.divider()

    # 3. Email Automation & Activity Log
    st.markdown("### 3. Automated Email Composer & Activity Log")
    smtp_ready = bool(settings.smtp_user and settings.smtp_app_password)
    demo_mode = st.toggle(
        "Demo Email Mode (safe local log without sending real emails)",
        value=settings.email_demo_mode or not smtp_ready,
        help="Disable only if SMTP_USER and SMTP_APP_PASSWORD are set in .env and you want to send real Gmail emails.",
    )

    e_labels = {
        f"{c['full_name']} — {c['email'] or 'No email'} ({c['recommendation']})": c
        for c in screened
    }
    e_choice = st.selectbox("Select Recipient Candidate", list(e_labels.keys()), key="email_cand_select")
    e_cand = e_labels[e_choice]

    default_type = "Shortlist Invite" if e_cand["recommendation"] == "Shortlist" else "Rejection"
    email_type = st.radio(
        "Email Template Type",
        ["Shortlist Invite", "Rejection"],
        index=0 if default_type == "Shortlist Invite" else 1,
        horizontal=True,
    )
    interview_slot = st.text_input(
        "Interview Date & Time Slot (used for Shortlist Invite)",
        value="Friday at 11:00 AM IST (Technical Panel)",
    )

    draft_subject, draft_body = draft_recruitment_email(
        e_cand, job, email_type=email_type, interview_slot=interview_slot
    )

    recipient_email = st.text_input("Recipient Email", value=e_cand.get("email") or "")
    subject = st.text_input("Subject", value=draft_subject)
    body = st.text_area("Email Body", value=draft_body, height=200)

    if st.button("Send / Log Recruitment Email", type="primary"):
        if not recipient_email.strip():
            st.error("Please enter a valid recipient email address.")
        else:
            result = send_or_log_email(
                candidate=e_cand,
                job=job,
                recipient_email=recipient_email,
                subject=subject,
                body=body,
                email_type=email_type,
                force_demo=demo_mode,
            )
            if result["delivery_mode"] == "SMTP Failed":
                st.error(f"SMTP failed (logged in activity log): {result['error']}")
            elif result["delivery_mode"] == "SMTP Sent":
                st.success(f"Email sent via SMTP to {recipient_email}!")
                st.rerun()
            else:
                st.success(f"Email logged in Demo Mode for {recipient_email} and HR status updated!")
                st.rerun()

    st.markdown("#### Email Activity Log")
    logs = list_email_logs(job["id"])
    if logs:
        log_df = pd.DataFrame(
            [
                {
                    "Time": item["sent_at"],
                    "Candidate": item["full_name"],
                    "To": item["recipient_email"],
                    "Type": item["email_type"],
                    "Delivery": item["delivery_mode"],
                    "Subject": item["subject"],
                }
                for item in logs
            ]
        )
        st.dataframe(log_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No recruitment emails sent or logged for this job yet.")


def main() -> None:
    """Main Streamlit page entry point."""
    jobs = list_jobs()
    selected_job, prefer_ai, provider, api_key, model_name = render_sidebar(jobs)

    st.title("HireWise AI — Recruitment Automation Dashboard")
    if not selected_job:
        st.warning("Create a job opening from the sidebar to get started.")
        return

    candidates = list_candidates_for_job(selected_job["id"])
    render_kpis(candidates)
    st.divider()

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "📤 Upload & Screen",
            "🏆 Candidate Leaderboard",
            "🔍 Candidate Deep Dive",
            "⚡ Recruitment Automation",
        ]
    )
    with tab1:
        render_upload_and_screen_tab(selected_job, candidates, prefer_ai, provider, api_key, model_name)
    with tab2:
        render_leaderboard_tab(candidates)
    with tab3:
        render_deep_dive_tab(candidates)
    with tab4:
        render_automation_tab(selected_job, candidates, prefer_ai, provider, api_key, model_name)


if __name__ == "__main__":
    main()
