"""Milestone 3 workspace. All decisions and durable state come from FastAPI.

The host supplies its authenticated API transport, keeping credentials out of
this module and preventing a second login or a second source of business rules.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Callable, Literal

import streamlit as st

Api = Callable[..., Any]
PREFIX = "/api/studio"
ATTENTION = {"failed", "awaiting_approval", "needs_attention", "uncertain", "reconciliation_required", "blocked"}


def _items(value: Any) -> list[dict]:
    return value if isinstance(value, list) else (value or {}).get("items", [])


def _read(api: Api, endpoint: str, **kwargs: Any) -> Any:
    try:
        return api("GET", endpoint, **kwargs)
    except Exception as exc:
        st.error(str(exc), icon=":material/error:")
        st.caption("The saved record has not been changed. Use Refresh to try loading it again.")
        return None


def _read_all(api: Api, endpoint: str) -> list[dict] | None:
    """Follow API pagination so counts and client-side filters cover all records."""
    first = _read(api, endpoint)
    if first is None:
        return None
    records = list(_items(first))
    total = first.get("total", len(records)) if isinstance(first, dict) else len(records)
    while len(records) < total:
        page = _read(api, f"{endpoint}?offset={len(records)}&limit=200")
        if page is None:
            return None
        rows = _items(page)
        if not rows:
            st.error("The record list changed while loading. Refresh to load a consistent view.")
            return None
        records.extend(rows)
    return records


def _mutate(api: Api, endpoint: str, payload: dict | None = None) -> Any:
    try:
        return api("POST", endpoint, payload=payload or {}, timeout=120)
    except Exception as exc:
        st.error(str(exc), icon=":material/error:")
        return None


def _label(value: Any) -> str:
    return str(value or "Not started").replace("_", " ").capitalize()


def _badge(value: Any) -> None:
    key = str(value or "not_started").lower()
    color: Literal["gray", "green", "orange", "blue"] = "gray"
    if key in {"completed", "delivered", "succeeded", "success", "selected", "connected", "ready"}:
        color = "green"
    elif key in ATTENTION or key in {"rejected", "partial", "not_configured"}:
        color = "orange"
    elif key in {"demo", "pending", "in_progress", "evaluating", "simulated"}:
        color = "blue"
    st.badge(_label(value), color=color)


def _date(value: Any) -> str:
    if not value:
        return "Not yet"
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if moment.tzinfo is None:  # SQLite returns the application's UTC timestamps without offsets.
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    except (TypeError, ValueError):
        return str(value)


def _record_mode(record: dict) -> str:
    """Historical interviews retain the evaluator that originally scored them."""
    return record.get("evaluation_mode") or record.get("mode") or ""


def _mode(value: Any) -> None:
    if value == "local":
        st.badge("Local AI", icon=":material/computer:", color="green")
    elif value == "demo":
        label = "Simulated evaluation" if os.getenv("COPILOT_WORKSPACE") == "original" else "Demo · simulated evaluation"
        st.badge(label, icon=":material/science:", color="blue")
    elif value:
        st.badge("Live evaluation" if value == "live" else _label(value), color="gray")


def _go(view: str, candidate: Any = None, report: Any = None) -> None:
    # Queue navigation because form handlers execute after the navigation widget
    # has rendered. Applying it at the next run also works for button callbacks.
    st.session_state["studio_next_view"] = view
    st.session_state["studio_candidate"] = candidate
    st.session_state["studio_report"] = report
    st.session_state.pop("studio_start", None)
    st.session_state.pop("studio_invitation", None)
    st.session_state.pop("studio_facilitating", None)


def _flash(text: str) -> None:
    st.session_state["studio_flash"] = text


def _select_activity(provider: str) -> None:
    st.session_state["studio_activity_provider"] = provider


def _progress(session: dict) -> str:
    return f"{session.get('answered_questions', 0)} / {session.get('total_questions', 0)} answered"


def _by_candidate(records: list[dict], candidate_id: int) -> list[dict]:
    return [row for row in records if row.get("candidate_id") == candidate_id]


def _latest(records: list[dict], candidate_id: int) -> dict:
    rows = _by_candidate(records, candidate_id)
    return max(rows, key=lambda row: str(row.get("generated_at") or row.get("created_at") or ""), default={})


def _start_form(api: Api, candidates: list[dict], selected_id: Any = None) -> None:
    if not candidates:
        st.info("Add a candidate or sync an ATS before starting an interview.")
        return
    options = {row["candidate_id"]: row for row in candidates}
    ids = list(options)
    chosen = st.selectbox(
        "Candidate", ids, index=ids.index(selected_id) if selected_id in ids else 0,
        format_func=lambda cid: f"{options[cid]['name']} · {options[cid].get('email') or 'No email'}",
        key="studio_start_candidate",
    )
    candidate = options[chosen]
    applications = {row["id"]: row for row in candidate.get("applications", [])}
    application_id = st.selectbox(
        "Application", [None, *applications],
        format_func=lambda aid: "Local interview · no ATS export" if aid is None else
        f"{applications[aid].get('role', 'Role')} · {applications[aid].get('provider', 'ATS')} · {applications[aid].get('external_id', aid)}",
        key=f"studio_start_application_{chosen}",
        help="Only this application receives an export. Other applications for the same person stay separate.",
    )
    target = applications.get(application_id, {})
    with st.form(f"studio_start_form_{chosen}_{application_id}"):
        role = st.text_input("Interview role", value=target.get("role") or candidate.get("role") or "Software engineer",
                             disabled=application_id is not None, max_chars=240,
                             key=f"studio_start_role_{chosen}_{application_id}")
        if application_id is not None:
            st.caption("The selected application determines the role and where the outcome will be sent.")
        st.caption("You can record answers during an interview or invite the candidate to respond in their own account.")
        submitted = st.form_submit_button("Start interview", type="primary", icon=":material/play_arrow:")
    if submitted:
        if not role.strip():
            st.error("Enter the job role before starting.")
            return
        with st.spinner("Creating the interview and saving its questions…"):
            result = _mutate(api, "/start-interview", {"candidate_id": chosen, "role": role.strip(), "ats_application_id": application_id})
        if result:
            _flash("Interview created. Open the interview below to collect answers.")
            _go("Candidates", candidate=chosen)
            st.rerun()


def _overview(api: Api, candidates: list[dict], sessions: list[dict], reports: list[dict], exports: list[dict]) -> None:
    metrics = [
        ("Candidates", len(candidates)),
        ("Interviews in progress", sum(s.get("status") in {"in_progress", "evaluating"} for s in sessions)),
        ("Completed reports", len(reports)),
        ("ATS needs attention", sum(e.get("state") in ATTENTION for e in exports)),
    ]
    with st.grid(columns=4, min_column_width=170):
        for name, value in metrics:
            st.metric(name, value, border=True)
    if st.button("Start interview", type="primary", icon=":material/add:", key="studio_open_start"):
        st.session_state["studio_start"] = not st.session_state.get("studio_start", False)
    if st.session_state.get("studio_start"):
        with st.container(border=True):
            st.subheader("Assign an interview")
            _start_form(api, candidates)
    dashboard = st.grid(columns=3, min_column_width=256, gap="medium")
    recent, attention = dashboard.cell(column_span=2), dashboard.cell()
    with recent:
        st.subheader("Recent interviews")
        if not sessions:
            st.info("No interviews yet. Start one with a candidate or import candidates from Integrations.")
        else:
            rows = sorted(sessions, key=lambda s: str(s.get("created_at", "")), reverse=True)[:8]
            st.dataframe([
                {"Candidate": row.get("candidate", "Candidate"), "Role": row.get("role"), "Progress": _progress(row), "State": _label(row.get("status"))}
                for row in rows
            ], hide_index=True, width="stretch", alt="Eight most recent interviews and saved progress")
            st.button("Browse candidates", key="studio_browse", on_click=_go, args=("Candidates",))
    with attention:
        st.subheader("Needs attention")
        pending = [row for row in exports if row.get("state") in ATTENTION]
        if not pending:
            st.success("No ATS updates need your attention.", icon=":material/check_circle:")
        for row in pending[:4]:
            with st.container(border=True):
                st.write(f"**{_label(row.get('provider'))}** · {_label(row.get('state'))}")
                st.caption(row.get("last_error") or "Review the report and approve the intended application update.")
                st.button("Open report", key=f"studio_attention_{row['id']}", on_click=_go, args=("Reports", None, row["report_id"]))


def _create_form(api: Api) -> None:
    with st.expander("Add a candidate", icon=":material/person_add:"):
        with st.form("studio_create_candidate"):
            name = st.text_input("Full name", max_chars=200, key="studio_create_name")
            email = st.text_input("Candidate email", max_chars=254, key="studio_create_email")
            role = st.text_input("Target role", max_chars=180, key="studio_create_role")
            st.caption("Use the candidate’s sign-in email. After assigning an interview, create an invitation code to link their account.")
            submit = st.form_submit_button("Create candidate")
        if submit:
            if not name.strip() or not role.strip() or "@" not in email:
                st.error("Enter a name, a valid email, and a target role.")
            else:
                result = _mutate(api, PREFIX + "/candidates", {"name": name.strip(), "email": email.strip(), "role": role.strip()})
                if result:
                    _flash("Candidate created. Assign an interview when you are ready.")
                    _go("Candidates", candidate=result["candidate_id"])
                    st.rerun()


def _candidate_roles(candidate: dict) -> list[str]:
    """Include all active application roles when searching and displaying a person."""
    roles = {str(a["role"]).strip() for a in candidate.get("applications", []) if a.get("role")}
    if candidate.get("role"):
        roles.add(str(candidate["role"]).strip())
    return sorted(roles - {""}, key=str.casefold) or ["Unspecified"]


def _candidates(api: Api, candidates: list[dict], sessions: list[dict], reports: list[dict], exports: list[dict]) -> None:
    chosen = st.session_state.get("studio_candidate")
    candidate = next((row for row in candidates if row["candidate_id"] == chosen), None)
    if candidate:
        _candidate_detail(api, candidate, sessions, reports, exports)
        return
    st.subheader("Candidates")
    _create_form(api)
    query = st.text_input("Search candidates", placeholder="Name, email, or role", key="studio_search", icon=":material/search:")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        role = st.selectbox("Role", ["All roles", *sorted({r for c in candidates for r in _candidate_roles(c)})], key="studio_role_filter")
        provider = st.selectbox("ATS source", ["All sources", *sorted({c.get("ats_source") or "Local" for c in candidates})], key="studio_provider_filter")
        state = st.selectbox("Interview state", ["All states", "Not started", "In progress", "Evaluating", "Failed", "Completed"], key="studio_state_filter")
        order = st.selectbox("Sort", ["Recently updated", "Name A–Z", "Latest score"], key="studio_candidate_sort")
    filtered = []
    for candidate in candidates:
        current = _latest(sessions, candidate["candidate_id"])
        status = _label(current.get("status"))
        roles = _candidate_roles(candidate)
        searchable = " ".join([candidate["name"], candidate.get("email") or "", *roles])
        if query.strip().casefold() not in searchable.casefold():
            continue
        if role != "All roles" and role not in roles:
            continue
        if provider != "All sources" and (candidate.get("ats_source") or "Local") != provider:
            continue
        if state != "All states" and status != state:
            continue
        filtered.append(candidate)
    if order == "Name A–Z":
        filtered.sort(key=lambda row: row["name"].casefold())
    elif order == "Latest score":
        filtered.sort(key=lambda row: _latest(reports, row["candidate_id"]).get("final_score", -1), reverse=True)
    else:
        filtered.sort(key=lambda row: str(row.get("updated_at") or ""), reverse=True)
    if not filtered:
        st.info("No candidates match these filters. Clear a filter or add a candidate.")
        return
    with st.container(horizontal=True, vertical_alignment="bottom"):
        per_page = st.selectbox("Per page", [6, 12, 24], key="studio_page_size")
        page_count = max(1, (len(filtered) + per_page - 1) // per_page)
        page = st.selectbox("Page", list(range(1, page_count + 1)), key="studio_candidate_page")
        layout = st.segmented_control("Layout", ["Cards", "Table"], default="Cards", key="studio_candidate_layout")
    st.caption(f"{len(filtered)} candidates · page {page} of {page_count}")
    visible = filtered[(page - 1) * per_page:page * per_page]
    if layout == "Table":
        st.dataframe([_candidate_row(c, sessions, reports, exports) for c in visible], hide_index=True, width="stretch", alt="Filtered candidate records with interview progress and latest score")
        selected = st.selectbox("Open candidate", [c["candidate_id"] for c in visible], format_func=lambda cid: next(c["name"] for c in visible if c["candidate_id"] == cid), key="studio_table_candidate")
        st.button("View candidate", on_click=_go, args=("Candidates", selected), key="studio_table_open")
    else:
        grid = st.grid(columns="auto", min_column_width=280, gap="medium")
        for candidate in visible:
            row = _candidate_row(candidate, sessions, reports, exports)
            with grid.cell():
                with st.container(border=True, height="stretch"):
                    initials = "".join(part[0] for part in candidate["name"].split()[:2]).upper()
                    st.badge(initials or "?", color="gray")
                    st.subheader(candidate["name"])
                    st.caption(row["Role"])
                    st.write(f"{row['ATS source']} · {row['Progress']}")
                    st.caption(f"Latest score: {row['Latest score']} · Delivery: {row['Delivery']}")
                    st.button("View candidate", key=f"studio_candidate_{candidate['candidate_id']}", on_click=_go, args=("Candidates", candidate["candidate_id"]), width="stretch")


def _candidate_row(candidate: dict, sessions: list[dict], reports: list[dict], exports: list[dict]) -> dict:
    latest_session = _latest(sessions, candidate["candidate_id"])
    latest_report = _latest(reports, candidate["candidate_id"])
    delivery = next((e for e in exports if e.get("report_id") == latest_report.get("report_id")), {})
    return {
        "Name": candidate["name"], "Role": " · ".join(_candidate_roles(candidate)),
        "ATS source": candidate.get("ats_source") or "Local",
        "Progress": _progress(latest_session) if latest_session else "Not started",
        "Latest score": f"{latest_report['final_score']:.1f} / 10" if latest_report else "—",
        "Delivery": _label(delivery.get("state")) if delivery else "No export",
    }


def _candidate_detail(api: Api, candidate: dict, sessions: list[dict], reports: list[dict], exports: list[dict]) -> None:
    st.button("Back to candidates", icon=":material/arrow_back:", on_click=_go, args=("Candidates",), key="studio_candidate_back")
    st.subheader(candidate["name"])
    st.caption(f"{candidate.get('email') or 'No email'} · {' · '.join(_candidate_roles(candidate))}")
    own_sessions = sorted(_by_candidate(sessions, candidate["candidate_id"]), key=lambda s: str(s.get("created_at", "")), reverse=True)
    own_reports = _by_candidate(reports, candidate["candidate_id"])
    facilitated_id = st.session_state.get("studio_facilitating")
    if facilitated_id and any(s["session_id"] == facilitated_id for s in own_sessions):
        st.button("Return to interview history", key="studio_facilitate_back", icon=":material/arrow_back:",
                  on_click=st.session_state.pop, args=("studio_facilitating", None))
        st.subheader("Recruiter-led interview")
        st.caption("Read each question aloud and record the candidate’s answer in their own words. Keep control of your recruiter account.")
        _answer_interview(api, facilitated_id)
        return
    with st.container(border=True):
        st.subheader("Applications")
        if candidate.get("applications"):
            for application in candidate["applications"]:
                st.write(f"**{application.get('role', 'Role')}** · {_label(application.get('provider'))} · {application.get('external_id')}")
                st.caption(f"External pipeline status: {application.get('status') or 'Not supplied'} · Mode: {application.get('mode', 'Not supplied')}")
        else:
            st.caption("Local candidate. Interviews generate reports without an ATS export target.")
        st.caption("External pipeline labels are separate from the interview's AI recommendation.")
    with st.expander("Assign an interview", expanded=not own_sessions, icon=":material/add:"):
        _start_form(api, [candidate], candidate["candidate_id"])
    st.subheader("Interview history")
    if not own_sessions:
        st.info("No interview has been assigned yet.")
    for session in own_sessions:
        with st.container(border=True):
            st.write(f"**{session.get('role')}**")
            with st.container(horizontal=True):
                _badge(session.get("status"))
                _mode(_record_mode(session))
            st.caption(f"{_progress(session)} · Started {_date(session.get('created_at'))}")
            report = next((r for r in own_reports if r.get("session_id") == session["session_id"]), None)
            if report:
                st.write(f"AI recommendation: **{report['recommendation']}** · **{report['final_score']:.1f} / 10**")
                st.button("Read report", key=f"studio_session_report_{session['session_id']}", on_click=_go, args=("Reports", None, report["report_id"]))
            elif session.get("status") != "completed":
                session_id = session["session_id"]
                st.button("Record interview answers", key=f"studio_facilitate_{session_id}",
                          on_click=st.session_state.__setitem__, args=("studio_facilitating", session_id),
                          icon=":material/edit_note:", type="primary")
                if candidate.get("linked"):
                    st.caption("This candidate can also answer from their own account.")
                else:
                    with st.expander("Invite candidate to answer online"):
                        st.caption("Share the code privately. The candidate signs in, opens Interview studio, and enters the code to link this profile.")
                        if st.button("Create invitation code", key=f"studio_invite_{session_id}"):
                            result = _mutate(api, f"{PREFIX}/sessions/{session_id}/invite")
                            if result:
                                st.session_state["studio_invitation"] = {"session_id": session_id, **result}
                        invitation = st.session_state.get("studio_invitation") or {}
                        if invitation.get("session_id") == session_id:
                            st.code(invitation["code"], language=None)
                            st.caption(f"Single use · Expires {_date(invitation['expires_at'])}")
            if st.toggle("View saved questions", key=f"studio_preview_{session['session_id']}"):
                detail = _read(api, f"{PREFIX}/sessions/{session['session_id']}")
                if detail:
                    for question in detail.get("questions", []):
                        with st.expander(f"{question['position']}. {question['question']}"):
                            st.text(question.get("answer") or "Not answered yet")
                            st.caption(_label(question.get("status")))
                            if question.get("error"):
                                st.warning(question["error"])
    st.subheader("Activity")
    events = [{"time": s.get("created_at"), "text": f"Interview assigned · {s.get('role')}"} for s in own_sessions]
    events += [{"time": r.get("generated_at"), "text": f"Report saved · AI recommendation {r['recommendation']}"} for r in own_reports]
    report_ids = {r["report_id"] for r in own_reports}
    events += [{"time": e.get("updated_at"), "text": f"{_label(e.get('provider'))} delivery · {_label(e.get('state'))}"} for e in exports if e.get("report_id") in report_ids]
    for event in sorted(events, key=lambda row: str(row["time"] or ""), reverse=True)[:20]:
        st.caption(f"{_date(event['time'])} · {event['text']}")
    if not events:
        st.caption("Interview and delivery activity will appear here.")


def _candidate_interview(api: Api) -> None:
    st.subheader("Your interview")
    st.caption("Take your time. Submit one answer at a time; accepted answers are saved securely.")
    data = _read_all(api, PREFIX + "/sessions")
    if data is None:
        return
    sessions = _items(data)
    if st.session_state.get("studio_new_assignment"):
        st.session_state.pop("studio_invite_code", None)
    with st.expander("Enter an invitation code", expanded=not sessions):
        st.caption("Use the account matching your recruiter’s invitation. The code links the invited profile to your account.")
        with st.form("studio_claim_invite"):
            code = st.text_input("Invitation code", type="password", key="studio_invite_code", max_chars=200)
            claim = st.form_submit_button("Accept invitation")
        if claim:
            if not code.strip():
                st.error("Enter the code shared by your recruiter.")
            else:
                result = _mutate(api, PREFIX + "/invitations/claim", {"code": code.strip()})
                if result:
                    st.session_state["studio_new_assignment"] = result["session_id"]
                    _flash(result.get("message") or "Interview linked to your account.")
                    st.rerun()
    if not sessions:
        st.info("No interviews yet. Ask your recruiter for an invitation code.")
        return
    ordered = sorted(sessions, key=lambda s: (s.get("status") == "completed", str(s.get("created_at", ""))))
    choices = {s["session_id"]: s for s in ordered}
    if (claimed := st.session_state.pop("studio_new_assignment", None)) in choices:
        st.session_state["studio_assigned_session"] = claimed
    selected = st.selectbox("Assigned interview", list(choices), format_func=lambda sid: f"{choices[sid].get('role')} · {_label(choices[sid].get('status'))}", key="studio_assigned_session")
    if selected:
        _answer_interview(api, selected)


def _answer_interview(api: Api, selected: str) -> None:
    """Display only the current question and saved progress for either interview mode."""
    session = _read(api, f"{PREFIX}/sessions/{selected}")
    if not session:
        return
    st.write(f"**{session['role']}**")
    _mode(_record_mode(session))
    if session.get("status") == "completed":
        for key in list(st.session_state):
            if isinstance(key, str) and key.startswith(f"studio_answer_{selected}_"):
                del st.session_state[key]
        st.success("Interview complete. Thank you — your answers have been saved and shared with your recruiting team.", icon=":material/check_circle:")
        return
    total = session.get("total_questions", 0)
    answered = session.get("answered_questions", 0)
    st.progress(answered / total if total else 0, text=f"{answered} of {total} answers accepted")
    questions = session.get("questions", [])
    question = next((q for q in questions if q["question_id"] == session.get("current_question_id")), None)
    if question is None:
        st.info("Your interview is being processed. Refresh to check the saved progress.")
        return
    with st.container(border=True):
        st.caption(f"QUESTION {question['position']} OF {total}")
        st.subheader(question["question"])
        if question.get("error") or question.get("status") == "failed":
            st.warning(question.get("error") or "Evaluation could not finish. Your answer is saved; submit again to retry.")
        if question.get("status") == "evaluating":
            if question.get("retry_allowed"):
                st.warning("The previous evaluation did not finish. Your saved answer is ready to retry.")
            else:
                st.info("Your saved answer is being evaluated. Refresh to check progress.")
        answer_key = f"studio_answer_{selected}_{question['question_id']}"
        if question.get("answer") is not None:
            st.session_state[answer_key] = question["answer"]
        else:
            st.session_state.setdefault(answer_key, "")
        with st.form(f"studio_answer_form_{selected}_{question['question_id']}"):
            answer = st.text_area("Your answer", height=260, max_chars=30000, key=answer_key,
                                  disabled=question.get("answer") is not None,
                                  help="Include a concrete example, your approach, and the result. Submitted answers are locked; a failed evaluation retries the same saved answer.")
            submit = st.form_submit_button("Retry saved answer" if question.get("retry_allowed") else "Save answer and continue", type="primary", disabled=question.get("status") == "evaluating" and not question.get("retry_allowed"), icon=":material/arrow_forward:")
        if submit:
            if not answer.strip():
                st.error("Write an answer before continuing. Blank answers are not accepted.")
                return
            with st.status("Saving your answer and evaluating it…", expanded=True) as status:
                if _record_mode(session) == "local":
                    st.caption("The local model is evaluating your answer on this PC.")
                else:
                    st.caption("The server is evaluating your answer. You can refresh to check saved progress.")
                result = _mutate(api, "/submit-answer", {"session_id": selected, "question_id": question["question_id"], "answer": answer})
                if result is None or result.get("status") == "failed":
                    status.update(label="Could not finish evaluation — your text is preserved", state="error")
                    if result:
                        st.session_state["studio_error_flash"] = result.get("message") or "Your answer is saved. Retry this answer to continue."
                        st.rerun()
                else:
                    status.update(label="Answer saved", state="complete")
                    _flash("Answer saved. Your progress is up to date.")
                    st.rerun()


def _reports(api: Api, reports: list[dict], exports: list[dict]) -> None:
    selected = st.session_state.get("studio_report")
    if selected:
        _report_detail(api, selected, exports)
        return
    st.subheader("Interview reports")
    st.caption("Immutable interview evidence. ATS delivery is tracked separately.")
    query = st.text_input("Search reports", placeholder="Candidate or role", key="studio_report_search", icon=":material/search:")
    decision = st.segmented_control("AI recommendation", ["All", "Selected", "Rejected"], default="All", key="studio_report_filter")
    filtered = [r for r in reports if query.casefold() in f"{r.get('candidate', '')} {r.get('role', '')}".casefold() and (decision in {None, "All"} or r.get("recommendation") == decision)]
    filtered.sort(key=lambda row: str(row.get("generated_at") or ""), reverse=True)
    if not filtered:
        st.info("No reports match this view. A report appears when every interview question has a valid evaluation.")
        return
    pages = list(range(1, (len(filtered) + 7) // 8 + 1))
    page = st.selectbox("Report page", pages, key="studio_report_page")
    for report in filtered[(page - 1) * 8:page * 8]:
        with st.container(border=True):
            with st.container(horizontal=True, horizontal_alignment="distribute"):
                st.write(f"**{report['candidate']}** · {report['role']}")
                st.badge(f"{report['final_score']:.1f} / 10 · {report['recommendation']}", color="green" if report["recommendation"] == "Selected" else "orange")
            with st.container(horizontal=True, vertical_alignment="center"):
                _mode(_record_mode(report))
                st.caption(f"{report['questions_answered']} questions · {_date(report.get('generated_at'))}")
            st.button("Read report", key=f"studio_report_{report['report_id']}", on_click=_go, args=("Reports", None, report["report_id"]))


def _export_controls(api: Api, export: dict) -> None:
    job_id = export["id"]
    st.write(f"**{_label(export.get('provider'))}** · {_label(export.get('mode'))}")
    _badge(export.get("state"))
    st.caption(f"Application: {export.get('external_application_id') or export.get('application_id')} · Attempts: {export.get('attempts', 0)}")
    if export.get("last_error"):
        st.warning(export["last_error"])
    state = export.get("state")
    action = None
    if state == "awaiting_approval":
        st.caption("Approval permits the configured live ATS transition for this application. Review the destination and report before approving.")
        consent = st.checkbox("I reviewed this report and application target", key=f"studio_export_consent_{job_id}")
        if st.button("Approve ATS update", key=f"studio_export_approve_{job_id}", disabled=not consent):
            action = "approve"
    elif state in {"failed", "uncertain", "reconciliation_required", "needs_attention"}:
        st.caption("A retry follows the server's reconciliation and duplicate-delivery safeguards.")
        if st.button("Retry delivery", key=f"studio_export_retry_{job_id}", icon=":material/refresh:"):
            action = "retry"
    elif state == "pending":
        if st.button("Send pending update", key=f"studio_export_run_{job_id}", icon=":material/sync:"):
            action = "run"
    elif state in {"in_progress", "processing"}:
        st.caption("A worker is processing this update. Refresh to check delivery.")
    elif state == "blocked":
        st.caption("Check the current role in the ATS. Start a new interview if the role or application changed.")
    if action:
        with st.spinner("Updating delivery…"):
            result = _mutate(api, f"{PREFIX}/exports/{job_id}/{action}")
        if result:
            _flash(result.get("message") or f"Delivery {_label(result.get('state') or result.get('status') or action).lower()}.")
            st.rerun()


def _report_detail(api: Api, report_id: Any, exports: list[dict]) -> None:
    st.button("Back to reports", icon=":material/arrow_back:", on_click=_go, args=("Reports",), key="studio_report_back")
    report = _read(api, f"{PREFIX}/reports/{report_id}")
    if not report:
        return
    header = st.grid(columns=3, min_column_width=250, gap="medium")
    with header.cell(column_span=2):
        st.subheader(report["candidate"])
        st.caption(f"{report['role']} · Generated {_date(report.get('generated_at'))}")
        _mode(_record_mode(report))
        if _record_mode(report) == "local":
            st.caption("Check the feedback against the original answers before making a hiring decision.")
    with header.cell():
        st.metric("Final interview score", f"{report['final_score']:.1f} / 10")
        st.caption("AI recommendation")
        _badge(report["recommendation"])
    with st.container(horizontal=True):
        if st.button("Prepare downloads", key=f"studio_downloads_{report_id}", type="primary", icon=":material/download:"):
            pdf = _read(api, f"{PREFIX}/reports/{report_id}/pdf", raw=True)
            snapshot = _read(api, f"{PREFIX}/reports/{report_id}/json", raw=True)
            if pdf is not None and snapshot is not None:
                st.session_state["studio_download"] = {"report_id": report_id, "pdf": pdf, "json": snapshot if isinstance(snapshot, (str, bytes)) else json.dumps(snapshot, indent=2)}
        download = st.session_state.get("studio_download", {})
        if download.get("report_id") == report_id:
            st.download_button("Download PDF", download["pdf"], file_name=f"interview-{report_id}.pdf", mime="application/pdf", key=f"studio_pdf_{report_id}", icon=":material/picture_as_pdf:")
            st.download_button("Download JSON", download["json"], file_name=f"interview-{report_id}.json", mime="application/json", key=f"studio_json_{report_id}")
    body = st.grid(columns=3, min_column_width=256, gap="medium")
    evidence, summary = body.cell(column_span=2), body.cell()
    with summary:
        with st.container(border=True):
            st.subheader("Scoring details")
            st.caption(f"{report['questions_answered']} of {report['total_questions']} questions evaluated")
            st.caption(f"The rounded average must exceed {report['threshold']:.1f} for a Selected recommendation. Recruiters make the hiring decision.")
            st.caption(f"Rubric: {report.get('rubric_version', 'Not supplied')} · Model: {report.get('model', 'Not supplied')}")
        with st.container(border=True):
            st.subheader("ATS delivery")
            deliveries = [e for e in exports if e.get("report_id") == report_id]
            if not deliveries:
                st.caption("No ATS application is linked. The report remains available for download.")
            for export in deliveries:
                _export_controls(api, export)
        with st.container(border=True):
            st.subheader("Human review")
            review = _read(api, f"{PREFIX}/reports/{report_id}/review")
            if review:
                st.write(_label(review.get("decision", "Reviewed")))
                st.text(review.get("note", ""))
                st.caption(f"{review.get('reviewer_name', '')} · {_date(review.get('reviewed_at'))}")
            else:
                st.caption("No separate reviewer decision is recorded. The AI recommendation above remains unchanged.")
            with st.form(f"studio_review_form_{report_id}"):
                decision = st.selectbox("Reviewer decision", ["hold", "advance", "decline"], format_func=_label, key=f"studio_review_decision_{report_id}")
                note = st.text_area("Review note", max_chars=4000, key=f"studio_review_note_{report_id}")
                submit_review = st.form_submit_button("Save human review", icon=":material/rate_review:")
            st.caption("Review is recorded separately. It does not change the AI score or automatically send an ATS update.")
            if submit_review:
                result = _mutate(api, f"{PREFIX}/reports/{report_id}/review", {"decision": decision, "note": note.strip()})
                if result:
                    _flash("Human review saved separately from the AI recommendation.")
                    st.rerun()
    with evidence:
        st.subheader("Recorded evidence")
        for name, label in (("strengths", "Strengths"), ("improvement_areas", "Areas to improve")):
            if report.get(name):
                st.write(f"**{label}**")
                for item in report[name]:
                    st.text(str(item))
        if not report.get("strengths") and not report.get("improvement_areas"):
            st.caption("Feedback below is taken from the saved question evaluations. No additional skill claims have been inferred.")
        for question in report.get("questions", []):
            with st.expander(f"Question {question['position']} · {question['score']:.1f} / 10", expanded=question["position"] == 1):
                st.write(f"**{question['question']}**")
                st.caption("CANDIDATE ANSWER")
                st.text(question.get("answer", ""))
                st.caption("EVALUATION FEEDBACK")
                st.text(question.get("feedback", ""))
                evidence_rows = question.get("evidence")
                if evidence_rows:
                    st.caption("RUBRIC EVIDENCE")
                    if isinstance(evidence_rows, dict):
                        for label, value in evidence_rows.items():
                            st.text(f"{label}: {value}")
                    elif isinstance(evidence_rows, list):
                        for item in evidence_rows:
                            st.text(json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else str(item))
                    else:
                        st.text(str(evidence_rows))


def _integrations(api: Api, exports: list[dict]) -> None:
    st.subheader("Integrations")
    st.caption("Import candidate applications and deliver interview outcomes to the intended record.")
    integrations = _read(api, PREFIX + "/integrations")
    if integrations is None:
        return
    grid = st.grid(columns="auto", min_column_width=300, gap="medium")
    for provider in _items(integrations):
        name = provider["provider"]
        capabilities = provider.get("capabilities", {})
        with grid.cell():
            with st.container(border=True, height="stretch"):
                st.subheader(provider.get("name") or _label(name))
                with st.container(horizontal=True):
                    _badge(provider.get("status"))
                    st.badge(f"Mode: {_label(provider.get('mode'))}", color="blue" if provider.get("mode") == "demo" else "gray")
                st.caption("Configuration supplied" if provider.get("configured") else "Configuration required")
                st.write(provider.get("detail") or "Test the connection before importing candidates.")
                if provider.get("connection_status"):
                    st.caption(f"Connection check: {_label(provider['connection_status'])}")
                st.caption(f"Last successful sync: {_date(provider.get('last_successful_sync') or provider.get('last_sync'))}")
                if isinstance(capabilities, dict):
                    st.caption(" · ".join(f"{_label(key)}: {'available' if enabled else 'unavailable'}" for key, enabled in capabilities.items() if isinstance(enabled, bool) and key not in {"configured", "connected", "implemented", "mock_tested", "live_verified", "adapter_boundary_implemented"}))
                    if capabilities.get("requirements") or capabilities.get("notes"):
                        with st.expander("Setup and provider behavior"):
                            for detail in [*capabilities.get("requirements", []), *capabilities.get("notes", [])]:
                                st.text(str(detail))
                st.caption("A configured connection is not a verified live integration.")
                with st.container(horizontal=True):
                    test = st.button("Test connection", key=f"studio_test_{name}")
                    can_sync = (provider.get("configured", False) or provider.get("mode") == "demo") and capabilities.get("list_candidates", True)
                    sync = st.button("Sync now", key=f"studio_sync_{name}", disabled=not can_sync, icon=":material/sync:")
                    st.button("View activity", key=f"studio_activity_{name}", on_click=_select_activity, args=(name,))
                if test or sync:
                    with st.spinner("Checking connection…" if test else "Importing candidate applications…"):
                        result = _mutate(api, f"{PREFIX}/integrations/{name}/{'test' if test else 'sync'}")
                    if result:
                        st.session_state[f"studio_provider_result_{name}"] = result
                result = st.session_state.get(f"studio_provider_result_{name}")
                if result:
                    state = result.get("status") or result.get("state")
                    message = result.get("message") or result.get("summary") or result.get("detail") or _label(state)
                    if state in {"failed", "error", "partial", "needs_attention"}:
                        st.warning(message)
                    else:
                        st.info(message)
                    counts = [(key, result[key]) for key in ("created", "updated", "skipped", "failed", "created_count", "updated_count") if key in result and isinstance(result[key], int)]
                    if counts:
                        st.caption(" · ".join(f"{_label(key)}: {count}" for key, count in counts))
    st.subheader("Sync activity")
    activity = _read(api, PREFIX + "/activity")
    if activity is not None:
        rows = _items(activity)
        provider_names = {p["provider"] for p in _items(integrations)} | {r["provider"] for r in rows}
        filter_provider = st.selectbox("Activity provider", ["All providers", *sorted(provider_names)], key="studio_activity_provider")
        rows = [r for r in rows if filter_provider == "All providers" or r["provider"] == filter_provider]
        if not rows:
            st.info("No sync activity yet. Test a provider and run a candidate sync to begin.")
        else:
            for row in sorted(rows, key=lambda r: str(r.get("created_at") or ""), reverse=True)[:30]:
                with st.expander(f"{_label(row.get('provider'))} · {_label(row.get('direction'))} · {_label(row.get('status'))} · {_date(row.get('created_at'))}"):
                    st.text(row.get("summary") or "Operation recorded")
                    st.caption(f"Created: {row.get('created_count', 0)} · Updated: {row.get('updated_count', 0)} · Mode: {row.get('mode', 'Not supplied')}")
                    if row.get("error"):
                        st.warning(row["error"])
    st.subheader("ATS delivery queue")
    if not exports:
        st.caption("Completed interviews linked to ATS applications create durable delivery jobs here.")
    for export in exports[:20]:
        with st.expander(f"{_label(export.get('provider'))} · {_label(export.get('state'))} · Application {export.get('external_application_id') or export.get('application_id')}"):
            st.button("Review linked report", key=f"studio_export_report_{export['id']}", on_click=_go, args=("Reports", None, export["report_id"]))
            _export_controls(api, export)


def render(api_request: Api, user: dict) -> None:
    """Render an authenticated Studio view without retaining another user's data."""
    identity = (user.get("user_id"), user.get("email"), user.get("role"))
    if st.session_state.get("studio_identity") != identity:
        for key in list(st.session_state):
            if isinstance(key, str) and key.startswith("studio_"):
                del st.session_state[key]
        st.session_state["studio_identity"] = identity
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.title("Interview studio", anchor=False, width="content")
        st.button("Refresh", icon=":material/refresh:", key="studio_refresh")
    if message := st.session_state.pop("studio_flash", None):
        st.success(message)
    if message := st.session_state.pop("studio_error_flash", None):
        st.warning(message)
    if user.get("role") == "candidate":
        _candidate_interview(api_request)
        return
    if user.get("role") not in {"recruiter", "hr_manager"}:
        st.error("A recruiter account is required to open this workspace.")
        return
    st.session_state.setdefault("studio_nav", "Overview")
    if next_view := st.session_state.pop("studio_next_view", None):
        st.session_state["studio_nav"] = next_view
    view = st.segmented_control("Studio navigation", ["Overview", "Candidates", "Reports", "Integrations"], key="studio_nav", width="stretch") or "Overview"
    # These scoped requests are deliberately refreshed on each interaction. No
    # global cache retains another user's candidate records or bearer credentials.
    with st.spinner("Loading saved workspace…"):
        candidate_data = _read_all(api_request, PREFIX + "/candidates")
        session_data = _read_all(api_request, PREFIX + "/sessions")
        report_data = _read_all(api_request, PREFIX + "/reports")
        export_data = _read_all(api_request, PREFIX + "/exports")
    if any(data is None for data in (candidate_data, session_data, report_data, export_data)):
        return
    candidates, sessions, reports, exports = map(_items, (candidate_data, session_data, report_data, export_data))
    current_mode = user.get("studio_evaluation_mode") or user.get("studio_mode")
    if view == "Overview" or (view == "Candidates" and not st.session_state.get("studio_facilitating")):
        with st.container(horizontal=True, vertical_alignment="center"):
            _mode(current_mode)
            if current_mode == "local":
                st.caption("New interviews run on this PC without API charges. ATS updates are simulated.")
        if current_mode != "demo" and any(_record_mode(s) == "demo" for s in sessions):
            st.caption("Some earlier interviews used simulated evaluation.")
    if view == "Overview":
        _overview(api_request, candidates, sessions, reports, exports)
    elif view == "Candidates":
        _candidates(api_request, candidates, sessions, reports, exports)
    elif view == "Reports":
        _reports(api_request, reports, exports)
    else:
        _integrations(api_request, exports)
