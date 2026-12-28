"""Role-based Recruitment Copilot interface for milestones 1–4."""

import os
from html import escape
from typing import Any, TYPE_CHECKING

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

if TYPE_CHECKING:
    from frontend.studio import render as render_studio
else:
    try:
        from frontend.studio import render as render_studio
    except ModuleNotFoundError:
        from studio import render as render_studio

load_dotenv()
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
WORKSPACE = os.getenv("COPILOT_WORKSPACE", "")
UPLOAD_LIMIT_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
ROLE_LABELS = {
    "Candidate": "candidate",
    "Institute / company": "recruiter",
    "Evaluator / moderator": "hr_manager",
}
ROLE_DESCRIPTIONS = {
    "Candidate": "Create a profile from your resume, explore open roles, and practice interviews.",
    "Institute / company": "Publish a job, review explainable matches, and prepare candidates for your ATS.",
    "Evaluator / moderator": "Review job postings and candidate profiles, then record fair human decisions.",
}
NAVIGATION = {
    "candidate": ["Dashboard", "My profile", "Job matches", "My applications", "Interview studio", "Interview practice", "Voice screening"],
    "recruiter": ["Dashboard", "Hiring analytics", "Interview studio", "Job postings", "Applications", "Candidates & matching", "Interview & screening", "Reports"],
    "hr_manager": ["Dashboard", "Hiring analytics", "Interview studio", "Approval queue", "Manage jobs", "Candidate reviews", "Delete candidate data", "Applications", "Interview & screening", "Reports"],
}

st.set_page_config(page_title="Recruitment Copilot", page_icon=":material/work:", layout="wide", initial_sidebar_state="expanded")


class ApiError(Exception):
    """API error carrying the HTTP status when the server responded."""
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def api_request(method: str, endpoint: str, *, payload: dict | None = None,
                files: dict | None = None, data: dict | None = None,
                timeout: int = 30, raw: bool = False) -> Any:
    headers = {}
    token = st.session_state.get("access_token")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.request(
            method, f"{API_BASE}{endpoint}", headers=headers, json=payload,
            files=files, data=data, timeout=timeout,
        )
    except requests.ConnectionError as exc:
        raise ApiError("The backend is offline. Start the FastAPI server and try again.") from exc
    except requests.Timeout as exc:
        raise ApiError("The backend took too long to respond. Try again.") from exc
    except requests.RequestException as exc:
        raise ApiError("Could not contact the backend.") from exc
    if not response.ok:
        try:
            detail = response.json().get("detail", "The request could not be completed.")
        except (ValueError, AttributeError):
            detail = "The request could not be completed."
        if isinstance(detail, list):
            detail = " · ".join(f"{e['loc'][-1]}: {e['msg']}" for e in detail)
        if method == "DELETE" and response.status_code == 405:
            detail = "The running backend does not support deletion. Restart the backend from the same project folder as this website."
        raise ApiError(str(detail), response.status_code)
    if raw:
        return response.content
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def try_api(method: str, endpoint: str, *, payload: dict | None = None,
            files: dict | None = None, data: dict | None = None,
            timeout: int = 30, raw: bool = False) -> Any | None:
    try:
        return api_request(method, endpoint, payload=payload, files=files, data=data, timeout=timeout, raw=raw)
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return None


def establish_session(result: dict) -> None:
    st.session_state.access_token = result["access_token"]
    st.session_state.current_user = result["user"]
    st.session_state.pop("active_page", None)
    st.session_state.pop("practice_questions", None)
    st.rerun()


def auth_screen() -> None:
    left, right = st.columns([1.08, 0.92], gap="large", vertical_alignment="center")
    with left:
        st.html("""<header style="background:#123b42;color:white;border-radius:20px;padding:clamp(24px,4vw,54px)">
            <h1 style="color:white;line-height:1.05;padding:0;margin:0 0 16px;font-size:clamp(32px,5vw,66px)">Recruitment<br>Copilot</h1>
            <p style="color:#dcf4ed;margin:0">Find a role, prepare for the interview and track your application.</p>
        </header>""")
        with st.container(border=True):
            st.subheader("For candidates", icon=":material/person_search:", anchor=False)
            st.write("Search approved jobs by skill or location, choose a resume profile and track your application.")
        with st.container(border=True):
            st.subheader("For companies and moderators", icon=":material/groups:", anchor=False)
            st.write("Publish a role, compare skills and experience, and share application updates with candidates.")

    with right:
        with st.container(border=True):
            st.subheader("Welcome", anchor=False)
            if WORKSPACE == "original":
                st.badge("My project", icon=":material/folder_open:", color="green")
                st.caption("Choose your usual workspace and sign in with your saved account.")
            elif WORKSPACE == "demo":
                st.badge("Sample project", icon=":material/science:", color="blue")
                st.caption("Use a sample account here. Open Start-My-Project.cmd for your own profiles.")
            else:
                st.caption("Sign in or create an account for your workspace.")
            mode = st.segmented_control("Account access", ["Sign in", "Create account", "Forgot password", "Verify email"], default="Sign in", key="auth_mode", wrap=True)
            if not mode:
                st.info("Choose an account action above.")
                return
            role = None
            if mode in {"Sign in", "Create account"}:
                role_label = st.selectbox("Workspace", list(ROLE_LABELS), key="auth_role")
                st.caption(ROLE_DESCRIPTIONS[role_label])
                role = ROLE_LABELS[role_label]

            if mode == "Create account":
                with st.form("register_form", border=False):
                    full_name = st.text_input("Full name", placeholder="Your name")
                    email = st.text_input("Email address", placeholder="you@example.com")
                    organization = st.text_input("Institute or company", placeholder="Optional") if role == "recruiter" else ""
                    password = st.text_input("Password", type="password", help="Use at least 10 characters.")
                    invite_code = st.text_input("Evaluator invite code", type="password") if role == "hr_manager" else ""
                    submitted = st.form_submit_button("Create account", type="primary", icon=":material/person_add:", width="stretch")
                if submitted:
                    try:
                        result = api_request("POST", "/api/auth/register", payload={
                            "full_name": full_name.strip(), "email": email.strip(), "password": password,
                            "role": role, "organization": organization, "invite_code": invite_code,
                        })
                        if result.get("access_token"):
                            establish_session(result)
                        st.success(result.get("message", "Account created."))
                        if result.get("development_token"):
                            st.info("Local development verification code:")
                            st.code(result["development_token"])
                            st.caption("Open Verify email and paste this code. Production codes arrive by email.")
                    except ApiError as exc:
                        st.error(str(exc), icon=":material/error:")
                if role == "hr_manager":
                    st.info("Evaluator accounts need an invite code configured by the project owner in the backend .env file.", icon=":material/key:")
            elif mode == "Sign in":
                with st.form("login_form", border=False):
                    email = st.text_input("Email address", placeholder="you@example.com")
                    password = st.text_input("Password", type="password", placeholder="Your account password")
                    submitted = st.form_submit_button("Sign in", type="primary", icon=":material/login:", width="stretch")
                if submitted:
                    try:
                        result = api_request("POST", "/api/auth/login", payload={"email": email.strip(), "password": password, "expected_role": role})
                        establish_session(result)
                    except ApiError as exc:
                        st.error(str(exc), icon=":material/error:")
            elif mode == "Forgot password":
                st.write("Enter your account email to request a reset code.")
                with st.form("request_password_reset", border=False):
                    reset_email = st.text_input("Account email", placeholder="you@example.com", key="reset_request_email")
                    request_reset = st.form_submit_button("Request reset code", type="primary", width="stretch")
                if request_reset:
                    result = try_api("POST", "/api/auth/password-reset/request", payload={"email": reset_email.strip()})
                    if result:
                        st.info(result["message"])
                        if result.get("development_token"):
                            st.write("Local reset code:")
                            st.code(result["development_token"])
                with st.form("complete_password_reset", border=False):
                    reset_token = st.text_input("Reset code", key="reset_code")
                    new_password = st.text_input("New password", type="password", help="Use at least 10 characters.", key="reset_new_password")
                    confirm_reset = st.form_submit_button("Change password", type="primary", width="stretch")
                if confirm_reset:
                    result = try_api("POST", "/api/auth/password-reset/confirm", payload={"token": reset_token.strip(), "new_password": new_password})
                    if result:
                        st.success(result["message"])
            else:
                st.write("Enter the verification code from your email, or request a new one.")
                with st.form("request_verification", border=False):
                    verify_email_address = st.text_input("Account email", placeholder="you@example.com", key="verify_request_email")
                    request_code = st.form_submit_button("Send or resend code", width="stretch")
                if request_code:
                    result = try_api("POST", "/api/auth/verification/request", payload={"email": verify_email_address.strip()})
                    if result:
                        st.info(result["message"])
                        if result.get("development_token"):
                            st.write("Local verification code:")
                            st.code(result["development_token"])
                with st.form("verify_email_form", border=False):
                    verification_token = st.text_input("Verification code", key="verify_email_token")
                    verify_submitted = st.form_submit_button("Verify email", type="primary", width="stretch")
                if verify_submitted:
                    result = try_api("POST", "/api/auth/verify-email", payload={"token": verification_token.strip()})
                    if result:
                        st.success(result["message"])


def sign_out() -> None:
    try:
        api_request("POST", "/api/auth/logout", timeout=8)
    except ApiError:
        pass
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()


def page_heading(title: str, subtitle: str) -> None:
    role = st.session_state.current_user["role_label"]
    st.html(f"""
        <header style="background:#123b42;color:white;border-radius:16px;padding:clamp(18px,3vw,36px);margin:0 0 10px">
          <small style="color:#afe9d8;font-weight:650">{escape(role)} workspace</small>
          <h1 style="color:white;line-height:1.12;margin:8px 0;padding:0;font-size:clamp(26px,4vw,40px)">{escape(title)}</h1>
          <p style="color:#e2efec;margin:0">{escape(subtitle)}</p>
        </header>""")


def go_to(page):
    st.session_state.active_page = page


def shortcuts(items):
    with st.container(horizontal=True):
        for page, label, icon in items:
            st.button(label, icon=f":material/{icon}:", on_click=go_to, args=(page,), key=f"shortcut_{page}")


def sidebar(user: dict) -> str:
    role = user["role"]
    pages = NAVIGATION[role]
    with st.sidebar:
        st.subheader("Recruitment Copilot", icon=":material/work:")
        project = {"original": "My project", "demo": "Sample project"}.get(WORKSPACE)
        st.caption(f"{project} · {user['role_label']}" if project else f"{user['role_label']} workspace")
        st.divider()
        selected = st.radio("Workspace navigation", pages, key="active_page", label_visibility="collapsed")
        st.divider()
        st.caption("Signed in as")
        st.write(user["full_name"])
        st.caption(user["email"])
        if user.get("organization"):
            st.caption(user["organization"])
        if st.button("Sign out", icon=":material/logout:", width="stretch"):
            sign_out()
    return selected


def load_data(endpoint: str) -> list[dict] | dict | None:
    return try_api("GET", endpoint, timeout=15)


def profile_summary(profile: dict) -> None:
    st.subheader(profile.get("name") or "Candidate profile", anchor=False)
    st.caption(profile.get("email") or "Email not found")
    if profile.get("review_status"):
        st.badge("Profile: " + profile["review_status"].replace("_", " ").title(), color="green" if profile["review_status"] == "approved" else "orange")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Contact**")
        st.write(profile.get("phone") or "Phone not found")
        st.markdown("**Education**")
        st.write(profile.get("education") or "Not found")
    with right:
        st.markdown("**Experience**")
        years = profile.get("experience_years")
        st.write(f"{years} years" if years is not None else profile.get("experience") or "Not found")
        st.markdown("**Skills**")
        skills = profile.get("skills") or []
        if skills:
            with st.container(horizontal=True, gap="small"):
                for skill in skills:
                    st.badge(skill, color="green")
        else:
            st.caption("No skills found")
    if profile.get("projects"):
        st.markdown("**Projects**")
        st.write(" · ".join(profile["projects"][:5]))
    if profile.get("review_notes"):
        st.info("Reviewer note: " + profile["review_notes"])
    report = profile.get("extraction_report") or {}
    if report:
        with st.expander("Resume extraction check", icon=":material/fact_check:"):
            st.metric("Key fields found", f"{report.get('fields_found', 0)} / {report.get('fields_checked', 0)}")
            checks = report.get("checks", {})
            if checks:
                status_rows = [{"Field": field.replace("_", " ").title(), "Check": "Found" if found else "Needs review"} for field, found in checks.items()]
                st.dataframe(pd.DataFrame(status_rows), hide_index=True, alt="Resume field presence checks")
            if report.get("warnings"):
                for warning in report["warnings"]:
                    st.warning(warning)
            st.caption(report.get("metric_note", "These checks show field presence, not extraction accuracy."))


def profile_editor(profile: dict, *, key_prefix: str) -> None:
    with st.expander("Edit extracted profile", icon=":material/edit:"):
        with st.form(f"edit_profile_{key_prefix}"):
            left, right = st.columns(2, gap="large")
            with left:
                name = st.text_input("Full name", value=profile.get("name", ""), key=f"{key_prefix}_name")
                email = st.text_input("Email address", value=profile.get("email", ""), key=f"{key_prefix}_email")
                phone = st.text_input("Phone number", value=profile.get("phone", ""), key=f"{key_prefix}_phone")
                education = st.text_area("Education", value=profile.get("education", ""), key=f"{key_prefix}_education")
            with right:
                experience_years = profile.get("experience_years")
                years = st.text_input("Years of experience", value="" if experience_years is None else str(experience_years), key=f"{key_prefix}_years")
                experience = st.text_area("Experience", value=profile.get("experience", ""), key=f"{key_prefix}_experience")
                skills = st.text_area("Skills (separate with commas)", value=", ".join(profile.get("skills") or []), key=f"{key_prefix}_skills")
            projects = st.text_area("Projects (one per line)", value="\n".join(profile.get("projects") or []), key=f"{key_prefix}_projects")
            certifications = st.text_area("Certifications (one per line)", value="\n".join(profile.get("certifications") or []), key=f"{key_prefix}_certs")
            submitted = st.form_submit_button("Save profile", type="primary", icon=":material/save:")
        if submitted:
            try:
                parsed_years = int(years) if years.strip() else None
                payload = {
                    "name": name, "email": email, "phone": phone, "education": education,
                    "experience": experience, "experience_years": parsed_years,
                    "education_details": profile.get("education_details", []),
                    "extraction_report": profile.get("extraction_report", {}),
                    "skills": [value.strip() for value in skills.split(",") if value.strip()],
                    "projects": [value.strip() for value in projects.splitlines() if value.strip()],
                    "certifications": [value.strip() for value in certifications.splitlines() if value.strip()],
                }
                api_request("PUT", f"/api/candidates/{profile['candidate_id']}", payload=payload)
                st.session_state.notice = "Profile saved. A reviewer will see that it has changed."
                st.rerun()
            except (ValueError, ApiError) as exc:
                st.error(str(exc))


def upload_resume_panel() -> None:
    with st.container(border=True):
        st.subheader("Upload your resume", icon=":material/upload_file:", anchor=False)
        st.write(f"PDF or DOCX · Up to {UPLOAD_LIMIT_MB} MB")
        uploaded = st.file_uploader("Choose a resume", type=["pdf", "docx"], max_upload_size=UPLOAD_LIMIT_MB, key="resume_file")
        if st.button("Extract and save profile", type="primary", icon=":material/auto_awesome:", disabled=uploaded is None, width="stretch") and uploaded is not None:
            try:
                result = api_request("POST", "/api/upload_resume", files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")}, timeout=90)
                st.session_state.latest_profile_id = result["candidate_id"]
                st.session_state.notice = "Profile extracted and saved. Please review the details below."
                st.rerun()
            except ApiError as exc:
                st.error(str(exc))


def candidate_dashboard(user: dict) -> None:
    page_heading("Candidate overview", "Review your resume, explore open roles and follow your applications.")
    try:
        metrics = api_request("GET", "/api/dashboard")
        cols = st.columns(5)
        for col, label, value in zip(cols, ["Profiles", "Open jobs", "Saved matches", "Applications", "Interview sessions"],
                                     [metrics["candidates"], metrics["jobs_open"], metrics["matches"], metrics["applications"], metrics["interview_sessions"]]):
            col.metric(label, value, border=True)
        profiles = api_request("GET", "/api/candidates")
        shortcuts([("Job matches", "Explore jobs", "search"), ("My applications", "Track applications", "inbox")])
        upload_resume_panel()
        st.space("small")
        with st.container(border=True):
            st.subheader("Resume profiles", icon=":material/contact_page:", anchor=False)
            if profiles:
                by_id = {profile["candidate_id"]: profile for profile in profiles}
                latest = st.session_state.pop("latest_profile_id", None)
                if latest in by_id:
                    st.session_state.dashboard_profile = latest
                selected = st.selectbox("Profile to review", list(by_id), key="dashboard_profile",
                                        format_func=lambda k: f"{by_id[k]['name'] or 'Resume'} · #{k}")
                profile_summary(by_id[selected])
                profile_editor(by_id[selected], key_prefix=f"candidate_{selected}")
            else:
                st.info("Upload a resume to create your first candidate profile.")
    except ApiError as exc:
        st.error(str(exc))


def my_profile_page() -> None:
    page_heading("My profile", "Check the extracted information and correct anything that needs attention.")
    profiles = load_data("/api/candidates")
    if profiles is None:
        return
    if not profiles:
        st.info("There is no profile yet. Upload your resume from the dashboard.")
        return
    for profile in profiles:
        with st.container(border=True):
            profile_summary(profile)
            profile_editor(profile, key_prefix=f"profile_{profile['candidate_id']}")


def display_score_details(explanation):
    if "components" in explanation:
        st.dataframe(pd.DataFrame(explanation["components"]), hide_index=True,
                     alt="Score and weight for each matching criterion")
    else:
        st.json(explanation)


def learning_resources(candidate_id: int, job_id: int) -> None:
    key = f"resources_{candidate_id}_{job_id}"
    panel = st.expander("Personal learning plan", icon=":material/school:", key=key, on_change="rerun")
    if not panel.open:
        return
    with panel:
        report = try_api("GET", f"/api/skill_gap?candidate_id={candidate_id}&job_id={job_id}")
        if not report:
            return
        st.text(report["summary"])
        for index, lesson in enumerate(report["learning_plan"]):
            st.divider()
            st.badge(lesson["priority"].title(), color="blue" if lesson["priority"] == "required" else "gray")
            st.text(lesson["skill"])
            st.text(lesson["advice"])
            st.text(lesson["exercise"])
            st.link_button(f"{lesson['course']} · {lesson['provider']}", lesson["url"],
                           icon=":material/open_in_new:", key=f"{key}_{index}")


def candidate_matches_page() -> None:
    page_heading("Job matches & skill gaps", "See saved comparisons and the skill gaps that can guide your next steps.")
    try:
        jobs = api_request("GET", "/api/jobs")
        matches = api_request("GET", "/api/matches")
        applications = api_request("GET", "/api/applications")
        profiles = api_request("GET", "/api/candidates")
    except ApiError as exc:
        st.error(str(exc))
        return
    if jobs:
        st.subheader("Open jobs")
        labels = {p["candidate_id"]: f"{p.get('name') or 'Profile'} · #{p['candidate_id']}" for p in profiles}
        profile_id = None
        if len(labels) == 1:
            profile_id = st.selectbox("Profile to apply with", list(labels), format_func=labels.__getitem__)
        elif labels:
            profile_id = st.selectbox("Profile to apply with", list(labels), format_func=labels.__getitem__, index=None)
        with st.container(border=True):
            query_col, location_col = st.columns([2, 1])
            keywords = query_col.text_input("Search jobs", placeholder="Job title, company or skill").casefold().split()
            locations = sorted({job["location"] for job in jobs if job.get("location")}, key=str.casefold)
            location = location_col.selectbox("Location", locations, index=None, placeholder="All locations")
            order_col, hide_col = st.columns([1, 1], vertical_alignment="bottom")
            sort_by = order_col.selectbox("Order jobs by", ["Newest first", "Job title", "Company"])
            hide_applied = hide_col.checkbox("Hide jobs this profile has applied to", disabled=profile_id is None)
        applications_by_job = {row["job_id"]: row for row in applications if row["candidate_id"] == profile_id}
        visible_jobs = []
        for job in jobs:
            searchable = " ".join([job["title"], job.get("company") or "", job.get("description") or "",
                                   *job.get("required_skills", []), *job.get("preferred_skills", [])]).casefold()
            if all(word in searchable for word in keywords) and (not location or job["location"] == location):
                if not (profile_id and hide_applied and job["job_id"] in applications_by_job):
                    visible_jobs.append(job)
        if sort_by != "Newest first":
            field = "title" if sort_by == "Job title" else "company"
            visible_jobs.sort(key=lambda job: (job.get(field) or "").casefold())
        st.caption(f"Showing {len(visible_jobs)} of {len(jobs)} open jobs")
        if not visible_jobs:
            st.info("Try a different search or clear a filter to see more jobs.")
        for job in visible_jobs:
            existing_application = applications_by_job.get(job["job_id"])
            with st.container(border=True):
                col1, col2 = st.columns([4, 1], vertical_alignment="center")
                with col1:
                    st.subheader(job["title"], anchor=False)
                    st.caption(f"{job.get('company') or 'Company not listed'} · {job.get('location') or 'Location unspecified'}")
                    minimum = job.get("min_experience")
                    if minimum is not None:
                        st.caption(f"Minimum experience · {minimum} years")
                    if job.get("education_requirement"):
                        st.caption(f"Minimum qualification · {job['education_requirement']}")
                with col2:
                    st.badge(existing_application["status"].title() if existing_application else "Open",
                             color="blue" if existing_application else "green")
                skills = job.get("required_skills") or []
                if skills:
                    with st.container(horizontal=True, gap="small"):
                        for skill in skills[:6]:
                            st.badge(skill, color="gray")
                        if len(skills) > 6:
                            st.caption(f"+{len(skills) - 6} more")
                if profile_id:
                    learning_resources(profile_id, job["job_id"])
                with st.expander("Job details and application"):
                    st.write(job.get("description", ""))
                    if len(skills) > 6:
                        st.write("Required skills", ", ".join(skills))
                    if existing_application:
                        st.success(f"Application status: {existing_application['status'].replace('_', ' ').title()}")
                    elif not profiles:
                        st.info("Upload a resume before applying to a job.")
                    else:
                        if profile_id is None:
                            st.info("Choose a profile above to apply.")
                            continue
                        with st.form(f"apply_{profile_id}_job_{job['job_id']}"):
                            source = st.selectbox("Where did you find this job?",
                                                  ["Company portal", "LinkedIn", "Naukri", "Referral", "Other"],
                                                  key=f"source_{profile_id}_{job['job_id']}")
                            cover_letter = st.text_area("Optional note to the company", max_chars=8000, key=f"application_note_{profile_id}_{job['job_id']}")
                            apply_submitted = st.form_submit_button("Apply to this job", type="primary")
                        if apply_submitted:
                            try:
                                api_request("POST", "/api/applications", payload={"job_id": job["job_id"], "candidate_id": profile_id, "cover_letter": cover_letter, "source": source})
                                st.session_state.notice = "Application submitted."
                                st.rerun()
                            except ApiError as exc:
                                st.error(str(exc))
    else:
        st.info("No approved jobs are open yet. Company job postings appear here after moderator approval.")
    st.subheader("Saved matches")
    if not matches:
        st.caption("Your profile will appear here after a company runs a job match.")
        return
    for match in matches:
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            with left:
                st.markdown(f"**{match['job_title']}**")
                st.caption(f"Skills found: {', '.join(match['matched_skills']) or 'none'} · Skills to build: {', '.join(match['missing_skills']) or 'none identified'}")
            with right:
                st.metric("Match score", f"{match.get('explanation', {}).get('weighted_score', match['score'])}%")
            with st.expander("How this comparison was made"):
                display_score_details(match["explanation"])
                st.caption("This is a review aid based on stated skills and experience. A person makes hiring decisions.")
            if match.get("suggestions"):
                st.markdown("**Suggested learning**")
                st.write(" · ".join(match["suggestions"]))


def candidate_applications_page() -> None:
    page_heading("My applications", "Track each application and withdraw it while it is still under review.")
    applications = load_data("/api/applications")
    if applications is None:
        return
    if not applications:
        st.info("You have not applied to any jobs yet. Open Job matches to browse approved postings.")
        return
    stage_labels = sorted({row["status"] for row in applications})
    stages = st.multiselect("Filter by application stage", stage_labels, format_func=str.title,
                            placeholder="All application stages")
    stage_help = {
        "applied": "Your application has been submitted.",
        "screened": "The company has screened your application.",
        "interview": "Your application is at the interview stage.",
        "offered": "The company recorded an offer.",
        "hired": "The company marked this application as hired.",
        "rejected": "The company closed this application.",
        "withdrawn": "You withdrew this application.",
    }
    applications = [row for row in applications if not stages or row["status"] in stages]
    for application in applications:
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            with left:
                st.subheader(application["job_title"], anchor=False)
                st.caption(f"Profile #{application['candidate_id']} · {application['candidate_name']}")
                st.caption(f"{application.get('company') or 'Company'} · Applied {application.get('created_at', '')[:10]}")
            with right:
                st.badge(application["status"].replace("_", " ").title(), color="green" if application["status"] == "offered" else "blue")
            st.caption(stage_help.get(application["status"], application["status"].title()))
            if application.get("reviewer_notes"):
                st.info("Company note: " + application["reviewer_notes"])
            if application["status"] in {"applied", "screened"}:
                with st.expander("Withdraw application"):
                    st.write("The company will see that you withdrew. You cannot reapply with this profile.")
                    withdraw = st.button("Confirm withdrawal", key=f"withdraw_application_{application['application_id']}")
                if withdraw:
                    try:
                        api_request("PATCH", f"/api/applications/{application['application_id']}", payload={"status": "withdrawn"})
                        st.session_state.notice = "Application withdrawn."
                        st.rerun()
                    except ApiError as exc:
                        st.error(str(exc))


def applications_page(user: dict) -> None:
    page_heading("Applicant inbox", "Review submissions by stage and send a progress note to the candidate.")
    applications = load_data("/api/applications")
    if applications is None:
        return
    if not applications:
        st.info("No applications have been submitted to your jobs yet." if user["role"] == "recruiter" else "No candidate applications are available yet.")
        return
    labels = {"applied": "Applied", "screened": "Screened", "interview": "Interview", "offered": "Offered", "hired": "Hired", "rejected": "Rejected", "withdrawn": "Withdrawn"}
    reviewer_states = ["screened", "interview", "offered", "hired", "rejected"]
    with st.container(border=True):
        search_col, stage_col = st.columns([2, 1])
        search = search_col.text_input("Find applications", placeholder="Candidate name or job title").casefold().split()
        stages = stage_col.multiselect("Application stages", list(labels), format_func=labels.__getitem__)
    applications = [row for row in applications if (not stages or row["status"] in stages)
                    and all(term in f"{row['candidate_name']} {row['job_title']}".casefold() for term in search)]
    st.caption(f"{len(applications)} matching applications")
    if not applications:
        st.info("Clear the search or change the selected stages.")
    for application in applications:
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            with left:
                st.subheader(application["job_title"], anchor=False)
                st.write(f"{application['candidate_name']} · {application['candidate_email']}")
                st.caption(f"{application.get('company') or 'Company'} · Applied {application.get('created_at', '')[:10]}")
            with right:
                st.badge(labels.get(application["status"], application["status"].title()), color="green" if application["status"] in {"offered", "hired"} else "blue")
            if application.get("cover_letter"):
                with st.expander("Candidate note"):
                    st.write(application["cover_letter"])
            if application["status"] == "withdrawn":
                st.caption("The candidate withdrew this application.")
                continue
            with st.form(f"application_review_{application['application_id']}"):
                current = application["status"] if application["status"] in reviewer_states else "screened"
                status_value = st.selectbox("Application stage", reviewer_states, index=reviewer_states.index(current), format_func=lambda value: labels[value], key=f"application_status_{application['application_id']}")
                note = st.text_area("Note for the candidate", value=application.get("reviewer_notes", ""), max_chars=4000, key=f"application_note_{application['application_id']}")
                submitted = st.form_submit_button("Save application update", type="primary")
            if submitted:
                try:
                    api_request("PATCH", f"/api/applications/{application['application_id']}", payload={"status": status_value, "reviewer_notes": note})
                    st.session_state.notice = "Application updated."
                    st.rerun()
                except ApiError as exc:
                    st.error(str(exc))


def reset_practice(questions: list[dict] | None = None) -> None:
    st.session_state.practice_questions = questions or []
    st.session_state.practice_session_id = None
    st.session_state.quiz_index = 0
    st.session_state.quiz_answers = {}
    st.session_state.practice_history_id = None


def quiz_feedback(result: dict) -> None:
    if result.get("is_correct") is True:
        st.success("Correct", icon=":material/check_circle:")
    elif result.get("is_correct") is False:
        st.warning("Incorrect", icon=":material/info:")
        st.text(f"Correct answer · {result['correct_answer']}")
    else:
        return
    st.text(result["explanation"])


def practice_quiz(questions: list[dict]) -> None:
    index = st.session_state.quiz_index
    item = questions[index]
    question_id = item["question_id"]
    answers = st.session_state.quiz_answers
    score = sum(result["is_correct"] is True for result in answers.values())
    total = len(questions)
    st.progress(len(answers) / total, text=f"{len(answers)} of {total} answered · {score} correct")
    with st.container(border=True):
        st.badge(f"Question {index + 1} of {total} · {item['category']}", color="blue")
        st.text(item["question"])
        if question_id not in answers:
            with st.form(f"quiz_{question_id}", border=False):
                choice = st.radio("Choose one answer", item["options"], index=None, key=f"choice_{question_id}")
                submitted = st.form_submit_button("Check answer", type="primary", icon=":material/check:")
            if submitted:
                if choice not in item["options"]:
                    st.warning("Choose an answer first.")
                    return
                result = try_api("POST", "/api/interview_simulation", payload={
                    "question_id": question_id, "answer": choice,
                    "session_id": st.session_state.practice_session_id,
                })
                if result:
                    st.session_state.practice_session_id = result["session_id"]
                    answers[question_id] = {**result, "answer": choice}
                    st.rerun()
            return
        saved = answers[question_id]
        st.text(f"Your answer · {saved['answer']}")
        quiz_feedback(saved)
        if index + 1 < total:
            if st.button("Next question", key=f"next_{question_id}", icon=":material/arrow_forward:", type="primary"):
                st.session_state.quiz_index += 1
                st.rerun()
        else:
            st.metric("Final quiz score", f"{score} / {total} ({score / total:.0%})", border=True)
            st.caption(f"All answers are saved in session #{st.session_state.practice_session_id}. Review it below or create another quiz above.")


def practice_history(sessions: list[dict]) -> None:
    st.subheader("Saved practice sessions")
    st.dataframe(pd.DataFrame(sessions), hide_index=True, alt="Your saved interview practice sessions")
    labels = {}
    for record in sessions:
        count = record["answer_count"]
        summary = (f"Quiz · {record['correct_count']} / {count} correct"
                   if record.get("question_type") == "mcq" else f"Written · {count} saved")
        labels[record["session_id"]] = f"Session #{record['session_id']} · {summary}"
    selected = st.selectbox("Review saved answers", list(labels), index=None, format_func=labels.__getitem__,
                            key="practice_history_id", placeholder="Choose a session")
    if selected is None:
        return
    detail = try_api("GET", f"/api/interview/sessions/{selected}")
    if not detail:
        return
    answers = detail["answers"]
    graded = [a for a in answers if isinstance(a.get("is_correct"), bool)]
    if graded:
        score = sum(a["is_correct"] for a in graded)
        st.metric("Correct multiple-choice answers", f"{score} / {len(graded)}", border=True)
    for answer in answers:
        with st.container(border=True):
            st.text(answer["question"])
            st.text(f"Your answer · {answer['answer']}")
            quiz_feedback(answer)
            if answer.get("reviewer_score") is not None:
                st.caption(f"Human review · {answer['reviewer_score']} / 5")
                if answer.get("reviewer_feedback"):
                    st.text(answer["reviewer_feedback"])


def interview_practice_page() -> None:
    page_heading("Interview practice", "Write a practice answer or take a quiz with instant feedback.")
    jobs = load_data("/api/jobs")
    if jobs is None:
        return
    if not jobs:
        st.info("Approved jobs will appear here. You can practice general interview questions after creating a profile.")
        jobs = []
    profiles = load_data("/api/candidates")
    if not profiles:
        st.info("Upload a resume to create practice questions for your profile.")
        shortcuts([("Dashboard", "Open candidate dashboard", "dashboard")])
        return
    profile_labels = {p["candidate_id"]: f"{p['name'] or 'Profile'} · #{p['candidate_id']}" for p in profiles}
    profile_id = st.selectbox("Practice profile", list(profile_labels), format_func=profile_labels.__getitem__)
    job_options = {"General practice": None, **{f"{j['title']} · {j.get('company') or 'Company'} · #{j['job_id']}": j["job_id"] for j in jobs}}
    selected_label = st.selectbox("Practice for a job", list(job_options), key="practice_job_choice")
    mode = st.segmented_control("Question type", ["Written", "Multiple choice (MCQ)"],
                                default="Written", required=True, key="practice_type")
    is_quiz = mode == "Multiple choice (MCQ)"
    context = (profile_id, job_options[selected_label], mode)
    if st.session_state.get("practice_context") != context:
        reset_practice()
        st.session_state.practice_context = context
    count = st.slider("Number of questions", 3, 8, 5)
    if is_quiz:
        st.caption("Quizzes use local questions. Check each answer once to save it and see the explanation.")
    providers = None if is_quiz else load_data("/api/integrations/status")
    use_external = False
    external_consent = False
    if isinstance(providers, dict) and providers.get("llm_configured"):
        use_external = st.checkbox("Use the configured external question generator", key="practice_use_external")
        if use_external:
            external_consent = st.checkbox("I agree to send the role title and skill names to that provider. No candidate name or email is sent.", key="practice_external_consent")
    if st.button("Create quiz" if is_quiz else "Create practice questions", type="primary", icon=":material/quiz:"):
        try:
            questions = api_request("POST", "/api/interview_questions", payload={
                "job_id": job_options[selected_label], "candidate_id": profile_id, "count": count,
                "question_type": "mcq" if is_quiz else "written",
                "use_external_llm": use_external, "external_data_consent": external_consent,
            })
            if not questions:
                raise ApiError("No questions were returned. Please try again.")
            if is_quiz and any(len(item.get("options") or []) != 4 for item in questions):
                raise ApiError("Quiz choices are unavailable. Restart the backend with the updated project files.")
            reset_practice(questions)
            if not is_quiz:
                source = questions[0].get("source", "local_templates")
                st.success("Questions are ready from the configured provider." if source == "configured_external_llm" else "Questions are ready from local skill-based templates.")
        except ApiError as exc:
            st.error(str(exc))
    questions = st.session_state.get("practice_questions", [])
    if questions:
        st.caption("Changing the profile, job or question type starts a new set. Saved answers stay in your history.")
    if questions and is_quiz:
        practice_quiz(questions)
    elif questions:
        for item in questions:
            with st.container(border=True):
                st.badge(item["category"], color="blue")
                st.markdown(f"**{item['question']}**")
                with st.form(f"answer_{item['question_id']}"):
                    answer = st.text_area("Your answer", key=f"answer_text_{item['question_id']}", height=120)
                    submitted = st.form_submit_button("Save answer", icon=":material/save:")
                if submitted:
                    try:
                        result = api_request("POST", "/api/interview_simulation", payload={
                            "question_id": item["question_id"], "answer": answer,
                            "session_id": st.session_state.get("practice_session_id"),
                        })
                        st.session_state.practice_session_id = result["session_id"]
                        st.success(result["message"])
                    except ApiError as exc:
                        st.error(str(exc))
    sessions = load_data("/api/interview/sessions")
    if isinstance(sessions, list) and sessions:
        practice_history(sessions)


def hiring_metrics(kpis: dict) -> None:
    def rate(key: str) -> str:
        return f"{kpis[key]}%" if kpis[key] is not None else "—"

    with st.container(horizontal=True):
        st.metric("Applications", kpis["applications"], border=True)
        st.metric("Shortlisted", kpis["shortlisted"], border=True)
        st.metric("Rejected", kpis["rejected"], border=True)
    with st.container(horizontal=True):
        st.metric("Active openings", kpis["active_jobs"], border=True)
        st.metric("Match accuracy*", rate("match_accuracy"), border=True)
        st.metric("Hiring success", rate("hiring_success_rate"), border=True)
    st.caption(f"* Agreement between matches of at least {kpis['match_threshold']}% and staff shortlisting "
               f"or rejection decisions across {kpis['match_sample']} reviewed matches. "
               "Hiring success is hires divided by applications. A dash means there are no observations yet.")


@st.fragment
def ranking_filter(rankings: list[dict], scope: str) -> None:
    search = st.text_input("Search candidates", placeholder="Name, profile number or role").strip().casefold()
    complete = st.checkbox("Show only applicants with complete scores")
    filtered = [r for r in rankings if (not complete or r["coverage"] == 100) and
                search in f"{r['candidate_name']} #{r['candidate_id']} {r['job_title']}".casefold()]
    if not filtered:
        st.info("No applicants match these filters.")
        return
    rows = [{"Applicant": r["candidate_name"], "Profile": r["candidate_id"], "Role": r["job_title"],
             "Stage": r["status"], "Skills %": r["skill_score"], "Experience %": r["experience_score"],
             "Education %": r["education_score"], "Interview %": r["interview_score"],
             "Points": r["final_score"], "Assessed weight": r["coverage"]} for r in filtered]
    st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Applicant rankings and component scores")
    lookup = {r["application_id"]: r for r in filtered}
    selection = st.selectbox("Check an applicant’s score", list(lookup), index=None, format_func=lambda n:
                             f"{lookup[n]['candidate_name']} · {lookup[n]['job_title']} · Application #{n}")
    if selection is not None:
        for part in lookup[selection]["components"]:
            value = "Pending" if part["score"] is None else f"{part['score']}%"
            st.text(f"{part['label']} · {value} · {part['weight']}% weight")
            st.caption(part["note"])
    if st.button("Prepare CSV for all rankings in this job selection", icon=":material/table_view:"):
        report = try_api("GET", "/api/analytics/rankings.csv" + scope, raw=True)
        if report:
            st.download_button("Download rankings", report, "applicant_rankings.csv", "text/csv",
                               icon=":material/download:", on_click="ignore")


def hiring_analytics() -> None:
    page_heading("Hiring analytics", "Review the funnel, applicant sources and required skills for each posting.")
    jobs = try_api("GET", "/api/jobs")
    if jobs is None:
        return
    choices = {0: "All postings", **{j["job_id"]: f"{j['title']} · #{j['job_id']}" for j in jobs}}
    selected = st.selectbox("Job posting", list(choices), format_func=choices.__getitem__)
    scope = f"?job_id={selected}" if selected else ""
    analytics = try_api("GET", "/api/analytics" + scope)
    if not analytics:
        return
    hiring_metrics(analytics["kpis"])
    if analytics["kpis"]["applications"]:
        left, right = st.columns(2, border=True)
        with left:
            st.subheader("Hiring funnel", anchor=False)
            st.bar_chart(pd.DataFrame(analytics["funnel"]), x="label", y="count", sort=False,
                         horizontal=True, x_label="Stage", y_label="Applications",
                         alt="Number of applications currently at or beyond each stage")
            st.caption("Shortlisting starts at screening. Selected includes offers and hires.")
        with right:
            st.subheader("Application sources", anchor=False)
            st.vega_lite_chart(pd.DataFrame(analytics["sources"]), {
                "mark": {"type": "arc", "innerRadius": 48},
                "encoding": {"theta": {"field": "count", "type": "quantitative"},
                             "color": {"field": "label", "type": "nominal", "title": "Source"},
                             "tooltip": [{"field": "label", "title": "Source"},
                                         {"field": "count", "title": "Applications"}]},
            }, width="stretch", alt="Where applicants learned about this posting")
    if analytics["skills"]:
        st.subheader("Skills in demand")
        st.bar_chart(pd.DataFrame(analytics["skills"][:12]), x="label", y="count", sort=False,
                     x_label="Skill", y_label="Openings", alt="Top required skills across active openings")
    st.subheader("Candidate rankings")
    st.caption("Skills 40%, experience 30%, education 20% and interview 10%. "
               "Points are provisional until all four criteria are assessed. Excludes practice, "
               "simulated interviews, withdrawn applications and rejections. A person makes each decision.")
    if analytics["rankings"]:
        ranking_filter(analytics["rankings"], scope)
    else:
        st.info("No applications to rank yet.")


def company_dashboard(user: dict) -> None:
    page_heading("Hiring overview" if user["role"] == "recruiter" else "Moderator overview", "Track open jobs, applications and decisions awaiting review.")
    try:
        metrics = api_request("GET", "/api/dashboard")
        summary = try_api("GET", "/api/analytics?summary_only=true")
        if summary:
            hiring_metrics(summary["kpis"])
        with st.container(horizontal=True):
            st.metric("Candidate profiles", metrics["candidates"], border=True)
            st.metric("Job postings", metrics["jobs"], border=True)
            st.metric("Saved matches", metrics["matches"], border=True)
        shortcuts([("Hiring analytics", "View rankings and analytics", "leaderboard")])
        if user["role"] == "hr_manager":
            shortcuts([("Approval queue", f"Review pending ({metrics['pending_approvals']})", "fact_check"),
                       ("Manage jobs", "Manage jobs", "work"), ("Candidate reviews", "Review profiles", "person_search")])
        else:
            shortcuts([("Job postings", "Post a job", "post_add"), ("Applications", "Review applications", "inbox")])
        jobs = api_request("GET", "/api/jobs")
        matches = api_request("GET", "/api/matches")
        with st.container(border=True):
            st.subheader("Application pipeline", anchor=False)
            pipeline = metrics.get("pipeline", {})
            if metrics.get("applications", 0):
                chart = pd.DataFrame({"Stage": list(pipeline), "Applications": list(pipeline.values())})
                st.bar_chart(chart, x="Stage", y="Applications", alt="Application counts across review stages")
            else:
                st.info("Applications submitted to your approved jobs will appear here.")
            st.caption("Counts come from explicit applications submitted by candidates and their saved review stages.")
        if jobs:
            st.subheader("Your latest job postings")
            table = [{"Job": job["title"], "Company": job["company"], "Status": job["status"], "Required skills": ", ".join(job["required_skills"])} for job in jobs[:10]]
            st.dataframe(pd.DataFrame(table), hide_index=True, alt="Your job postings and their approval status")
        if matches:
            st.subheader("Recent candidate matches")
            table = [{"Candidate": m["candidate_name"], "Job": m["job_title"], "Fit": f"{m['score']}%", "Missing skills": ", ".join(m["missing_skills"])} for m in matches[:10]]
            st.dataframe(pd.DataFrame(table), hide_index=True, alt="Recent explainable candidate and job matches")
        if metrics.get("pending_approvals"):
            st.info(f"{metrics['pending_approvals']} item(s) need moderator review before they can be used.")
    except ApiError as exc:
        st.error(str(exc))


def job_postings_page(user: dict) -> None:
    page_heading("Job postings", "Add a job manually or upload a description. New posts wait for moderator approval.")
    mode = st.segmented_control("Create job from", ["Enter details", "Upload description"], default="Enter details", key="job_create_mode")
    education = st.selectbox("Minimum qualification", ["Diploma", "Bachelor", "Master", "Doctorate"],
                             index=None, placeholder="No minimum")
    if mode == "Enter details":
        with st.container(border=True):
            with st.form("create_job_form"):
                title = st.text_input("Job title", placeholder="Senior Machine Learning Engineer")
                cols = st.columns(2)
                company = cols[0].text_input("Company", value=user.get("organization", ""))
                location = cols[1].text_input("Location", placeholder="City or remote")
                description = st.text_area("Job description", height=180, placeholder="Describe the role, responsibilities, and requirements. Add at least 40 characters.")
                required = st.text_input("Required skills", placeholder="Python, SQL, Machine Learning")
                preferred = st.text_input("Preferred skills", placeholder="Docker, AWS")
                min_years = st.number_input("Minimum experience (years)", min_value=0, max_value=60, value=None, placeholder="No minimum")
                submit = st.form_submit_button("Submit job for approval", type="primary", icon=":material/post_add:")
            if submit:
                try:
                    job = api_request("POST", "/api/jobs", payload={
                        "title": title, "company": company, "location": location, "description": description,
                        "required_skills": [v.strip() for v in required.split(",") if v.strip()],
                        "preferred_skills": [v.strip() for v in preferred.split(",") if v.strip()],
                        "min_experience": min_years,
                        "education_requirement": education or "",
                    })
                    st.session_state.notice = f"{job['title']} is saved and waiting for moderator approval."
                    st.rerun()
                except ApiError as exc:
                    st.error(str(exc))
    else:
        with st.container(border=True):
            with st.form("upload_jd_form"):
                jd_file = st.file_uploader("Job description file", type=["pdf", "docx", "txt"], max_upload_size=UPLOAD_LIMIT_MB, key="jd_file")
                title = st.text_input("Job title")
                company = st.text_input("Company", value=user.get("organization", ""))
                location = st.text_input("Location")
                min_years = st.number_input("Minimum experience (years)", min_value=0, max_value=60, value=None, placeholder="No minimum", key="jd_min_years")
                submit = st.form_submit_button("Extract and submit", type="primary", icon=":material/upload_file:")
            if submit:
                if not jd_file:
                    st.error("Choose a job description file first.")
                else:
                    form_data = {"title": title, "company": company, "location": location}
                    form_data["education_requirement"] = education or ""
                    if min_years is not None:
                        form_data["min_experience"] = str(int(min_years))
                    try:
                        job = api_request("POST", "/api/upload_jd", files={"file": (jd_file.name, jd_file.getvalue(), jd_file.type or "application/octet-stream")}, data=form_data, timeout=60)
                        st.session_state.notice = f"Extracted {len(job['required_skills'])} skills. Posting is waiting for moderator approval."
                        st.rerun()
                    except ApiError as exc:
                        st.error(str(exc))
    jobs = load_data("/api/jobs")
    if jobs:
        st.subheader("Your saved jobs")
        for job in jobs:
            with st.container(border=True):
                left, right = st.columns([4, 1], vertical_alignment="center")
                with left:
                    st.markdown(f"**{job['title']}** · {job.get('company') or 'Company'}")
                    st.caption(f"{job.get('location') or 'Location not listed'} · Skills: {', '.join(job.get('required_skills') or []) or 'not found'}")
                with right:
                    st.badge(job["status"].replace("_", " ").title(), color="green" if job["status"] == "active" else "orange")


def matching_page() -> None:
    page_heading("Candidates & matching", "Compare resume profiles with your job criteria and inspect every score component.")
    try:
        jobs = api_request("GET", "/api/jobs")
        integrations = api_request("GET", "/api/integrations/status")
    except ApiError as exc:
        st.error(str(exc))
        return
    jobs = [job for job in jobs if job["status"] == "active"]
    if not jobs:
        st.info("Create a job posting first. It will become available for matching after moderator approval.")
        return
    job_labels = {f"{job['title']} · {job['status'].replace('_', ' ')} (#{job['job_id']})": job for job in jobs}
    with st.container(border=True):
        job_label = st.selectbox("Job", list(job_labels), key="match_job_select")
        job_id = job_labels[job_label]["job_id"]
        candidates = load_data(f"/api/candidates?job_id={job_id}&limit=500")
        matches = load_data(f"/api/matches?job_id={job_id}")
        if candidates is None or matches is None:
            return
        options = {f"{c['name'] or 'Candidate'} · #{c['candidate_id']}": c for c in candidates}
        candidate_label = st.selectbox("Candidate", ["All applicants", *options], key="match_candidate_select")
        if not options:
            st.info("This posting has no applicants yet.")
        if st.button("Run explainable match", disabled=not options, type="primary", icon=":material/compare_arrows:"):
            candidate = options.get(candidate_label)
            try:
                results = api_request("POST", "/api/match_candidates", payload={
                    "job_id": job_labels[job_label]["job_id"],
                    "candidate_id": candidate["candidate_id"] if candidate else None,
                }, timeout=45)
                matches = api_request("GET", f"/api/matches?job_id={job_labels[job_label]['job_id']}")

                st.success(f"Saved {len(results)} comparison(s). A human must review each result.")
            except ApiError as exc:
                st.error(str(exc))
    selected_job = job_labels[job_label]["job_id"]
    rows = {row["match_id"]: row for row in matches}
    selected_candidate = options.get(candidate_label)
    results = [row for row in rows.values() if row["job_id"] == selected_job
               and (not selected_candidate or row["candidate_id"] == selected_candidate["candidate_id"])]
    results.sort(key=lambda row: row.get("explanation", {}).get("weighted_score", row["score"]), reverse=True)
    if not results:
        st.caption("No matches have been calculated yet.")
        return
    for item in results:
        candidate = item.get("candidate", {})
        candidate_id = item.get("candidate_id") or candidate.get("candidate_id")
        job_id = item.get("job_id") or job_labels[job_label]["job_id"]
        name = candidate.get("name") or item.get("candidate_name") or "Candidate profile"
        with st.container(border=True):
            main, score_col = st.columns([4, 1], vertical_alignment="center")
            with main:
                st.subheader(name, anchor=False)
                st.caption(candidate.get("email", "") or "")
                st.write("Matched skills: " + (", ".join(item.get("matched_skills", [])) or "none identified"))
                st.write("Required skill gaps: " + (", ".join(item.get("missing_skills", [])) or "none identified"))
            with score_col:
                st.metric("Match score", f"{item.get('explanation', {}).get('weighted_score', item['score'])}%")
            with st.expander("Score details & suggestions"):
                display_score_details(item.get("explanation", {}))
                st.caption(item.get("method", "A reviewer makes the hiring decision."))
                if item.get("suggestions"):
                    st.markdown("**Suggested learning**")
                    st.write(" · ".join(item["suggestions"]))
            if candidate_id and job_id:
                learning_resources(candidate_id, job_id)
            match_id = item.get("match_id")
            if match_id:
                stage_choices = ["matched", "screened", "interview", "offered", "hired", "declined"]
                current_stage = item.get("stage", "matched")
                with st.form(f"pipeline_stage_{match_id}"):
                    next_stage = st.selectbox("Internal match stage", stage_choices, index=stage_choices.index(current_stage) if current_stage in stage_choices else 0, key=f"stage_select_{match_id}")
                    stage_saved = st.form_submit_button("Save match stage")
                if stage_saved:
                    try:
                        api_request("PATCH", f"/api/matches/{match_id}/stage", payload={"stage": next_stage})
                        st.session_state.notice = f"Pipeline stage saved as {next_stage}."
                        st.rerun()
                    except ApiError as exc:
                        st.error(str(exc))
            if candidate_id:
                job = job_labels.get(job_label)
                if job and job["status"] == "active":
                    external_consent = False
                    if integrations.get("ats_webhook_configured"):
                        external_consent = st.checkbox(
                            "I have permission to send this candidate’s profile to the configured ATS webhook.",
                            key=f"ats_consent_{candidate_id}_{job_id}",
                        )
                    action_label = "Send to configured ATS" if external_consent else "Save to local mock ATS"
                    if st.button(action_label, key=f"ats_{candidate_id}_{job_id}", icon=":material/sync:"):
                        try:
                            result = api_request("POST", "/api/ats/sync", payload={
                                "candidate_id": candidate_id, "job_id": job_id,
                                "external_consent": external_consent,
                            })
                            st.success(result["message"])
                        except ApiError as exc:
                            st.warning(str(exc))
                else:
                    st.caption("Moderator approval is needed before a job can be sent to the mock ATS.")


def voice_feedback(assessment: dict) -> None:
    if assessment.get("self_reported_confidence") is not None:
        st.caption(f"Self-reported confidence · {assessment['self_reported_confidence']}/5")
    feedback = assessment.get("evaluation")
    if feedback:
        st.caption("Local AI coaching on the transcript · Scores out of 100")
        with st.container(horizontal=True):
            for criterion in ["technical", "communication", "evidence", "overall"]:
                st.metric(criterion.title(), feedback.get(criterion, "—"), border=True)
        st.text(feedback["feedback"])
        if feedback.get("quote"):
            st.text(f"From the answer · {feedback['quote']}")
    if assessment.get("human_score") is not None:
        st.caption(f"Moderator score · {assessment['human_score']}/5")
        st.text(assessment.get("human_feedback", ""))


def candidate_voice_screening() -> None:
    page_heading("Voice screening", "Record a response or type your answer, then check what you want to share.")
    profiles = try_api("GET", "/api/candidates?limit=500")
    if not profiles:
        if profiles is not None:
            st.info("Add a resume profile before submitting your first answer.")
        return
    labels = {p["candidate_id"]: f"{p['name']} · #{p['candidate_id']}" for p in profiles}
    person = st.selectbox("Your profile", list(labels), format_func=labels.__getitem__,
                          index=0 if len(labels) == 1 else None)
    if not person:
        return
    applications = try_api("GET", "/api/applications")
    if applications is None:
        return
    jobs = {0: "General screening", **{
        a["job_id"]: f"{a['job_title']} · {a['company']} · #{a['job_id']}" for a in applications
        if a["candidate_id"] == person and a["status"] in {"applied", "screened", "interview", "offered"}
    }}
    job = st.selectbox("Application", list(jobs), format_func=jobs.__getitem__, key=f"voice_job_{person}")
    version = st.session_state.get("voice_version", 0)
    prefix = f"voice_{person}_{job}_{version}"
    scope = {"candidate_id": str(person)}
    if job:
        scope["job_id"] = str(job)
    local_ai = st.session_state.current_user.get("studio_evaluation_mode") == "local"
    with st.container(border=True):
        st.subheader("Your response", anchor=False)
        question = st.text_input("Question", "Describe a project and how you checked the results.",
                                 key=prefix + "_question", max_chars=500)
        recording = st.audio_input("Record an answer (optional)", key=prefix + "_audio")
        upload = {"file": ("answer.wav", recording.getvalue(), "audio/wav")} if recording else None
        if recording and len(recording.getvalue()) > min(10, UPLOAD_LIMIT_MB) * 1024 * 1024:
            st.warning("Record a shorter answer to stay within the audio size limit.")
            return
        providers = try_api("GET", "/api/integrations/status") if recording else None
        if providers and providers.get("transcription_configured"):
            permission = st.checkbox("Allow the configured transcription provider to process this recording.",
                                     key=prefix + "_permission")
            if st.button("Transcribe recording", disabled=not permission):
                preview = try_api("POST", "/api/voice/transcribe", data={**scope, "consent": "true"},
                                  files=upload, timeout=90)
                if preview:
                    st.session_state[prefix + "_text"] = preview["transcript"]
                    st.session_state[prefix + "_provider"] = True
        with st.form(prefix + "_submit", border=False):
            answer = st.text_area("Review or type your transcript", key=prefix + "_text", max_chars=3000)
            confidence = st.selectbox("Your confidence (optional)", [1, 2, 3, 4, 5], index=None,
                                      placeholder="1 is lowest, 5 is highest", key=prefix + "_confidence")
            coach = local_ai and st.checkbox("Use local AI to coach me on the transcript.", key=prefix + "_ai")
            if not local_ai:
                st.caption("Local AI is unavailable. A human can still review your response.")
            consent = st.checkbox("I agree to save this answer and any recording for authorized reviewers.",
                                  key=prefix + "_consent")
            submitted = st.form_submit_button("Submit answer", type="primary", icon=":material/send:")
        if submitted:
            if not consent or not question.strip() or not (answer.strip() or recording):
                st.warning("Add a question, an answer and your consent before submitting.")
            elif coach and not answer.strip():
                st.warning("Add a transcript to request local AI coaching.")
            else:
                data = {**scope, "question": question, "transcript": answer, "consent": "true",
                        "allow_local_ai": str(coach).lower(),
                        "source": "provider" if st.session_state.get(prefix + "_provider") else "manual"}
                if confidence is not None:
                    data["confidence"] = str(confidence)
                result = try_api("POST", "/api/voice/answers", data=data, files=upload, timeout=90)
                if result:
                    saved_id = result["screening_id"]
                    st.session_state.voice_version = version + 1
                    message = f"Saved answer #{saved_id} for review."
                    if coach:
                        with st.spinner("Preparing feedback on your transcript…"):
                            rating = try_api("POST", f"/api/voice/{saved_id}/evaluate", timeout=125)
                        if not rating:
                            message += " Coaching was unavailable. Retry below."
                    st.session_state.notice = message
                    st.rerun()
    st.subheader("Your submitted answers")
    records = try_api("GET", "/api/screening") or []
    saved = [s for s in records if s["candidate_id"] == person and s.get("my_submission")]
    if not saved:
        st.caption("Your feedback will appear here after you submit an answer.")
    for row in saved:
        record_id = row["screening_id"]
        review = row.get("assessment") or {}
        with st.container(border=True):
            st.caption(f"Answer #{record_id} · {row['status'].replace('_', ' ').title()}")
            st.text(review.get("question", ""))
            st.text(row.get("transcript") or "Audio response")
            if row["has_audio"] and st.button("Play recording", key=f"play_{record_id}"):
                audio = try_api("GET", f"/api/voice/{record_id}/audio", raw=True)
                if audio:
                    st.audio(audio, alt="Your saved voice screening response")
            voice_feedback(review)
            if local_ai and review.get("allow_local_ai") and not review.get("evaluation"):
                if st.button("Retry coaching", key=f"retry_voice_{record_id}"):
                    if try_api("POST", f"/api/voice/{record_id}/evaluate", timeout=125):
                        st.rerun()


def interview_screening_page() -> None:
    page_heading("Interview & screening", "Record screening notes, listen to answers and give feedback.")
    candidates = load_data("/api/candidates")
    jobs = load_data("/api/jobs")
    if candidates is None or jobs is None:
        return
    integrations = load_data("/api/integrations/status") or {}
    candidate_options = {f"{c.get('name') or 'Profile'} · #{c['candidate_id']}": c for c in candidates}
    job_options = {"General screening": None, **{f"{job['title']} · #{job['job_id']}": job for job in jobs}}
    with st.container(border=True):
        st.subheader("Record a voice screening", anchor=False)
        job_label = st.selectbox("Job", list(job_options), key="screen_job")
        job = job_options[job_label]
        if job and st.session_state.current_user["role"] == "recruiter":
            eligible = load_data(f"/api/candidates?job_id={job['job_id']}&limit=500") or []
            candidate_options = {f"{c['name'] or 'Profile'} · #{c['candidate_id']}": c for c in eligible}
        candidate_label = st.selectbox("Candidate", list(candidate_options), key="screen_candidate",
                                       placeholder="No applicants for this job")
        transcript = st.text_area("Transcript or screening notes", placeholder="Type the transcript here if speech-to-text is not configured.")
        audio = st.audio_input("Or record an answer in your browser", key="screen_audio")
        candidate_transcription_consent = False
        if isinstance(integrations, dict) and integrations.get("transcription_configured"):
            candidate_transcription_consent = st.checkbox(
                "The candidate agreed to send this audio to the configured transcription provider.",
                key="screen_transcription_consent",
            )
        if st.button("Save for human review", disabled=candidate_label is None, type="primary", icon=":material/record_voice_over:"):
            candidate = candidate_options[candidate_label]
            job = job_options[job_label]
            form_data = {"candidate_id": str(candidate["candidate_id"]), "transcript": transcript}
            form_data["candidate_consent_to_transcribe"] = str(candidate_transcription_consent).lower()
            if job:
                form_data["job_id"] = str(job["job_id"])
            files = None
            if audio:
                files = {"file": ("screening.wav", audio.getvalue(), "audio/wav")}
            try:
                result = api_request("POST", "/api/screening", data=form_data, files=files, timeout=60)
                st.success(result["message"])
            except ApiError as exc:
                st.error(str(exc))
    try:
        sessions = api_request("GET", "/api/interview/sessions")
        screenings = api_request("GET", "/api/screening")
        if sessions:
            st.subheader("Interview sessions")
            st.dataframe(pd.DataFrame(sessions), hide_index=True, alt="Saved interview sessions")
            session_options = {f"Session #{item['session_id']} · {item['answer_count']} saved answer(s)": item["session_id"] for item in sessions}
            selected_session = st.selectbox("Open a session", list(session_options), key="review_interview_session")
            detail = try_api("GET", f"/api/interview/sessions/{session_options[selected_session]}")
            if detail:
                for answer in detail["answers"]:
                    with st.container(border=True):
                        st.markdown("**Question:** " + answer["question"])
                        st.markdown("**Candidate answer:**")
                        st.write(answer["answer"])
                        quiz_feedback(answer)
                        if answer.get("reviewer_score") is not None:
                            st.metric("Human review score", f"{answer['reviewer_score']}/5")
                            if answer.get("reviewer_feedback"):
                                st.caption(answer["reviewer_feedback"])
                        if st.session_state.current_user["role"] == "hr_manager":
                            with st.form(f"interview_review_{answer['result_id']}"):
                                review_score = st.select_slider("Human review score", options=[1, 2, 3, 4, 5], value=3, key=f"answer_score_{answer['result_id']}")
                                review_feedback = st.text_area("Reviewer feedback", key=f"answer_feedback_{answer['result_id']}")
                                review_submitted = st.form_submit_button("Save answer review")
                            if review_submitted:
                                try:
                                    api_request("POST", f"/api/interview/results/{answer['result_id']}/review", payload={"score": review_score, "feedback": review_feedback})
                                    st.session_state.notice = "Interview answer review saved."
                                    st.rerun()
                                except ApiError as exc:
                                    st.error(str(exc))
        st.subheader("Voice screening records")
        if not screenings:
            st.caption("There are no screening recordings yet.")
        for record in screenings:
            name = next((c.get("name") for c in candidates if c["candidate_id"] == record["candidate_id"]), "Candidate")
            with st.container(border=True):
                st.markdown(f"**{name}** · Screening #{record['screening_id']}")
                st.badge(record["status"].replace("_", " ").title(), color="orange" if record["status"] == "pending_review" else "green")
                assessment = record.get("assessment") or {}
                if assessment.get("question"):
                    st.text(assessment["question"])
                if record.get("transcript"):
                    st.text(record["transcript"])
                voice_feedback(assessment)
                if record.get("has_audio"):
                    audio_bytes = try_api("GET", f"/api/screening/{record['screening_id']}/audio", raw=True)
                    if audio_bytes:
                        st.audio(audio_bytes, format="audio/wav", alt="Candidate screening recording")
                if assessment.get("automated_transcription"):
                    st.caption("Draft created with assisted transcription and reviewed by the submitter.")
                if st.session_state.current_user["role"] == "hr_manager" and record["status"] == "pending_review":
                    with st.form(f"screen_review_{record['screening_id']}"):
                        score = st.select_slider("Human review score", options=[1, 2, 3, 4, 5], value=3, key=f"screen_score_{record['screening_id']}")
                        feedback = st.text_area("Reviewer notes", key=f"screen_note_{record['screening_id']}")
                        submitted = st.form_submit_button("Save screening review")
                    if submitted:
                        try:
                            api_request("POST", f"/api/screening/{record['screening_id']}/review", payload={"score": score, "feedback": feedback})
                            st.session_state.notice = "Human screening assessment saved."
                            st.rerun()
                        except ApiError as exc:
                            st.error(str(exc))
    except ApiError as exc:
        st.error(str(exc))


def manage_jobs_page() -> None:
    page_heading("Manage jobs", "Find a posting, check its publication status or remove it from the site.")
    jobs = load_data("/api/jobs")
    if jobs is None:
        return
    statuses = {"pending_review": "Pending review", "active": "Active", "rejected": "Rejected"}
    for col, (value, label) in zip(st.columns(3), statuses.items()):
        col.metric(label, sum(job["status"] == value for job in jobs), border=True)
    if not jobs:
        st.info("There are no job postings.")
        return
    with st.container(border=True):
        left, right = st.columns([2, 1])
        term = left.text_input("Search postings", placeholder="Title, company or posting ID").strip().casefold()
        stage = right.selectbox("Status", list(statuses), index=None, format_func=statuses.__getitem__,
                                placeholder="All statuses", key="manage_job_status")
    filtered = [job for job in jobs if (not stage or job["status"] == stage)
                and term in f"{job['title']} {job['company']} #{job['job_id']}".casefold()]
    if not filtered:
        st.info("No postings match these filters.")
    for job in filtered:
        job_id = job["job_id"]
        with st.container(border=True):
            left, right = st.columns([3, 1])
            left.subheader(job["title"], anchor=False)
            left.caption(f"{job['company']} · {job['location'] or 'Location unspecified'} · Posting #{job_id}")
            right.badge(statuses.get(job["status"], job["status"]), color="green" if job["status"] == "active" else "orange")
            if st.session_state.get("remove_job_id") != job_id:
                if st.button("Delete posting", icon=":material/delete:", key=f"remove_job_{job_id}"):
                    st.session_state.remove_job_id = job_id
                    st.rerun()
                continue
            st.warning(f"Delete {job['title']} (#{job_id}) and its applications, matches, skill-gap reports, approvals and local ATS events? Interview and screening records are kept.")
            with st.container(horizontal=True):
                if st.button("Confirm deletion", type="primary", key=f"confirm_job_{job_id}"):
                    try:
                        result = api_request("DELETE", f"/api/jobs/{job_id}")
                    except ApiError as exc:
                        if exc.status_code != 404 or str(exc) != "Job not found.":
                            st.error(str(exc))
                            continue
                        result = {"message": "This posting was already removed."}
                    st.session_state.pop("remove_job_id", None)
                    st.session_state.notice = result["message"]
                    st.rerun()
                if st.button("Cancel", key=f"cancel_job_{job_id}"):
                    st.session_state.pop("remove_job_id", None)
                    st.rerun()


def approvals_page() -> None:
    page_heading("Approval queue", "Review job postings before candidates can see them or companies can match profiles.")
    try:
        approvals = api_request("GET", "/api/approvals")
        jobs = api_request("GET", "/api/jobs")
    except ApiError as exc:
        st.error(str(exc))
        return
    job_by_id = {job["job_id"]: job for job in jobs}
    shortcuts([("Manage jobs", "Manage or delete a posting", "work")])
    pending = [item for item in approvals if item["decision"] == "pending"]
    if not pending:
        st.success("No job posting approval requests are waiting.")
        return
    for approval in pending:
        job = job_by_id.get(approval["entity_id"])
        with st.container(border=True):
            if job:
                st.subheader(job["title"], anchor=False)
                st.caption(f"{job.get('company') or 'Company not listed'} · {job.get('location') or 'Location not listed'}")
                st.write(job["description"])
                st.markdown("**Required skills:** " + (", ".join(job["required_skills"]) or "Not extracted"))
                if job.get("preferred_skills"):
                    st.markdown("**Preferred skills:** " + ", ".join(job["preferred_skills"]))
            notes = st.text_area("Review notes", key=f"approval_note_{approval['approval_id']}")
            left, right = st.columns(2)
            if left.button("Approve posting", key=f"approve_{approval['approval_id']}", type="primary", icon=":material/check:"):
                review_job(approval["approval_id"], "approved", notes)
            if right.button("Reject posting", key=f"reject_{approval['approval_id']}", icon=":material/close:"):
                review_job(approval["approval_id"], "rejected", notes)


def review_job(approval_id: int, decision: str, notes: str) -> None:
    try:
        api_request("POST", f"/api/approvals/{approval_id}/review", payload={"decision": decision, "notes": notes})
        st.session_state.notice = f"Job posting {decision}."
        st.rerun()
    except ApiError as exc:
        st.error(str(exc))


def candidate_reviews_page() -> None:
    page_heading("Candidate profile reviews", "Check extracted details and record a human review decision.")
    candidates = load_data("/api/candidates")
    if candidates is None:
        return
    if not candidates:
        st.info("No candidate profiles have been saved yet.")
        return
    for candidate in candidates:
        with st.container(border=True):
            profile_summary(candidate)
            with st.expander("Full candidate profile"):
                st.write("**Education:**", candidate.get("education") or "Not found")
                st.write("**Experience:**", candidate.get("experience") or "Not found")
                st.write("**Projects:**", " · ".join(candidate.get("projects") or []) or "Not found")
                st.write("**Certifications:**", " · ".join(candidate.get("certifications") or []) or "Not found")
            with st.form(f"candidate_review_{candidate['candidate_id']}"):
                decision = st.selectbox("Review decision", ["needs_changes", "approved", "rejected"], key=f"candidate_decision_{candidate['candidate_id']}")
                notes = st.text_area("Reviewer note", key=f"candidate_note_{candidate['candidate_id']}")
                submitted = st.form_submit_button("Save candidate review", type="primary")
            if submitted:
                try:
                    api_request("POST", f"/api/candidates/{candidate['candidate_id']}/review", payload={"decision": decision, "notes": notes})
                    st.session_state.notice = "Candidate review saved."
                    st.rerun()
                except ApiError as exc:
                    st.error(str(exc))


def candidate_data_deletion_page() -> None:
    page_heading("Delete candidate data", "Remove a candidate profile and its connected records from this app.")
    previous_result = st.session_state.pop("candidate_deletion_notice", None)
    if previous_result:
        st.success(
            f"Deleted {previous_result['candidate_profiles_deleted']} profile(s) and "
            f"{sum(count for key, count in previous_result['related_records_deleted'].items() if key not in {'candidate_accounts', 'candidate_profiles'})} related record(s). "
            f"Removed {previous_result['uploaded_files_removed']} uploaded file(s)."
        )
        if previous_result["uploaded_files_needing_manual_cleanup"]:
            st.warning("Some files were outside the managed uploads folder or could not be removed. Check the server storage manually.")
        if previous_result["uploaded_files_still_used_by_other_records"]:
            st.info("A stored file is still referenced by another record, so it was left in place.")
        if not previous_result["candidate_account_deleted"]:
            st.info("The candidate login account remains. Choose the full account option next time to remove the account and all its profiles.")
        st.warning("This only removes data stored in Recruitment Copilot. Any copy already sent to an external ATS must be removed there separately.")

    candidates = load_data("/api/candidates")
    if candidates is None:
        return
    if not candidates:
        st.info("There are no candidate profiles to delete.")
        return

    candidate_by_id = {item["candidate_id"]: item for item in candidates}
    candidate_ids = list(candidate_by_id)
    selected_id = st.selectbox(
        "Candidate profile",
        candidate_ids,
        format_func=lambda value: f"#{value} · {candidate_by_id[value].get('name') or 'Name not found'} · {candidate_by_id[value].get('email') or 'Email not found'}",
        key="delete_candidate_selection",
    )
    selected_candidate = candidate_by_id[selected_id]
    scope_options = ["Selected profile and linked records"]
    if selected_candidate.get("account_deletion_available"):
        scope_options.append("Entire candidate account and all its profiles")
    scope = st.selectbox("What should be deleted?", scope_options, key="delete_candidate_scope")
    if scope.startswith("Entire"):
        st.warning("This also deletes the candidate's login account and every profile owned by it. They will no longer be able to sign in.")
    else:
        st.caption("The login account stays active. The profile, applications, matches, practice interviews and screening records will be removed.")
    st.warning("Completed Interview studio reports are retained, including the candidate’s name, answers and evaluation evidence. Copies already sent to an external ATS remain there.")

    with st.form("confirm_candidate_data_deletion"):
        confirmation = st.text_input("Type DELETE to confirm", help="This action cannot be undone from the app.")
        submitted = st.form_submit_button("Permanently delete candidate data", type="primary", icon=":material/delete:")
    if submitted:
        if confirmation.strip() != "DELETE":
            st.error("Type DELETE exactly, then submit again.")
            return
        try:
            delete_account = scope.startswith("Entire")
            result = api_request("DELETE", f"/api/candidates/{selected_id}?delete_account={str(delete_account).lower()}")
            st.session_state.candidate_deletion_notice = result
            st.rerun()
        except ApiError as exc:
            st.error(str(exc))


def reports_page(user: dict) -> None:
    page_heading("Reports", "Choose a job to export applicant profiles and their saved match scores.")
    try:
        metrics = api_request("GET", "/api/dashboard")
        jobs = api_request("GET", "/api/jobs")
    except ApiError as exc:
        st.error(str(exc))
        return
    columns = st.columns(4)
    for column, label, key in zip(columns, ["Candidate profiles", "Jobs", "Matches", "Interviews"], ["candidates", "jobs", "matches", "interviews"]):
        column.metric(label, metrics.get(key, 0), border=True)
    job_options = {"All permitted candidate records": None, **{f"{job['title']} · #{job['job_id']}": job["job_id"] for job in jobs}}
    selected = st.selectbox("Report scope", list(job_options), key="report_job")
    query = f"?job_id={job_options[selected]}" if job_options[selected] else ""
    report = try_api("GET", f"/api/reports/candidates.csv{query}", raw=True)
    if report is not None:
        st.download_button("Download candidate report (CSV)", report, file_name="candidate_report.csv", mime="text/csv", icon=":material/download:")
    st.caption("Reports show saved profile fields and match scores. The matching score is an explainable review aid, not an automated hiring decision.")


def main() -> None:
    if not st.session_state.get("access_token") or not st.session_state.get("current_user"):
        auth_screen()
        return
    user = st.session_state.current_user
    try:
        # Check the server-side session on every app run. Revoked or expired tokens are cleared.
        checked_user = api_request("GET", "/api/auth/me", timeout=8)
        st.session_state.current_user = checked_user
        user = checked_user
    except ApiError as exc:
        if exc.status_code not in {401, 403}:
            st.error(str(exc))
            if st.button("Reconnect", icon=":material/refresh:"):
                st.rerun()
            return
        st.session_state.clear()
        st.warning("Your sign-in expired. Please sign in again.")
        auth_screen()
        return
    page = sidebar(user)
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    if page == "Interview studio":
        render_studio(api_request, user)
        return
    if page == "Hiring analytics" and user["role"] in {"recruiter", "hr_manager"}:
        hiring_analytics()
        return
    if user["role"] == "candidate":
        {"Dashboard": lambda: candidate_dashboard(user), "My profile": my_profile_page,
         "Job matches": candidate_matches_page, "My applications": candidate_applications_page,
         "Interview practice": interview_practice_page, "Voice screening": candidate_voice_screening}[page]()
    elif user["role"] == "recruiter":
        {"Dashboard": lambda: company_dashboard(user), "Job postings": lambda: job_postings_page(user),
         "Applications": lambda: applications_page(user), "Candidates & matching": matching_page, "Interview & screening": interview_screening_page,
         "Reports": lambda: reports_page(user)}[page]()
    else:
        {"Dashboard": lambda: company_dashboard(user), "Approval queue": approvals_page, "Manage jobs": manage_jobs_page,
         "Candidate reviews": candidate_reviews_page, "Delete candidate data": candidate_data_deletion_page,
         "Applications": lambda: applications_page(user), "Interview & screening": interview_screening_page,
         "Reports": lambda: reports_page(user)}[page]()


main()
