"""Exercise Studio interactions using the real Streamlit runtime and a scoped API fake.

Backend ownership, scoring, and export reliability have separate API tests. These
tests check that UI controls send the right IDs and preserve useful failure states.
"""
from copy import deepcopy

from streamlit.testing.v1 import AppTest


def studio_script(api, user):
    from frontend.studio import render
    render(api, user)


class StudioAPI:
    def __init__(self):
        self.calls = []
        self.fail_evaluation = False
        self.review = None
        self.candidates = [
            {"candidate_id": i, "name": f"Candidate {i:02d}", "email": f"person{i}@example.test",
             "role": "Data engineer" if i % 2 else "Designer", "ats_source": "lever" if i % 2 else None,
             "updated_at": f"2026-12-{i:02d}T12:00:00Z", "applications": []}
            for i in range(1, 11)
        ]
        self.candidates[0]["applications"] = [
            {"id": 11, "external_id": "opp-a", "provider": "lever", "role": "Data engineer", "status": "Screen", "mode": "demo"},
            {"id": 12, "external_id": "opp-b", "provider": "lever", "role": "Team lead", "status": "Review", "mode": "demo"},
        ]
        self.sessions = [{
            "session_id": "session-a", "candidate_id": 1, "candidate": "Candidate 01", "role": "Data engineer",
            "status": "in_progress", "mode": "demo", "total_questions": 2, "answered_questions": 0,
            "current_question_id": "question-a", "created_at": "2026-12-01T12:00:00Z",
            "questions": [
                {"question_id": "question-a", "position": 1, "question": "Describe a data quality problem you solved.", "answer": None, "status": "not_started", "error": None, "retry_allowed": False},
                {"question_id": "question-b", "position": 2, "question": "How do you test a pipeline?", "answer": None, "status": "not_started", "error": None, "retry_allowed": False},
            ],
        }]
        self.reports = [{
            "report_id": "report-a", "session_id": "session-complete", "candidate_id": 1, "candidate": "Candidate 01", "role": "Data engineer",
            "final_score": 7.0, "raw_average": 7.04, "recommendation": "Rejected", "questions_answered": 1, "total_questions": 1,
            "generated_at": "2026-12-01T12:00:00Z", "mode": "demo", "model": "deterministic-demo", "rubric_version": "v1", "threshold": 7.0,
            "questions": [{"question_id": "completed-q", "position": 1, "question": "Explain your solution.", "answer": "I measured and tested the changes.", "score": 7.04, "feedback": "Relevant evidence; explain the tradeoff.", "evidence": {"reasoning": "Measured changes"}}],
        }]
        self.exports = [{"id": 21, "report_id": "report-a", "provider": "lever", "mode": "live", "state": "awaiting_approval", "attempts": 0,
                         "application_id": 11, "external_application_id": "opp-a", "last_error": None, "created_at": "2026-12-01T12:00:00Z"}]

    def __call__(self, method, endpoint, **kwargs):
        self.calls.append((method, endpoint, deepcopy(kwargs)))
        if method == "POST":
            return self.post(endpoint, kwargs.get("payload") or {})
        if endpoint == "/api/studio/candidates":
            result = self.candidates
        elif endpoint == "/api/studio/sessions":
            result = {"items": self.sessions, "total": len(self.sessions)}
        elif endpoint.startswith("/api/studio/sessions/"):
            result = next(s for s in self.sessions if s["session_id"] == endpoint.rsplit("/", 1)[-1])
        elif endpoint == "/api/studio/reports":
            result = {"items": self.reports, "total": len(self.reports)}
        elif endpoint.endswith("/pdf"):
            result = b"%PDF-1.4 fixture"
        elif endpoint.endswith("/json"):
            result = b'{"recommendation":"Rejected","final_score":7.0}'
        elif endpoint.endswith("/review"):
            result = self.review
        elif endpoint.startswith("/api/studio/reports/"):
            result = next(r for r in self.reports if r["report_id"] == endpoint.rsplit("/", 1)[-1])
        elif endpoint == "/api/studio/exports":
            result = self.exports
        elif endpoint == "/api/studio/integrations":
            result = [{"provider": provider, "name": provider.capitalize(), "mode": "demo", "configured": True,
                       "capabilities": {"list_candidates": True, "export_outcome": True}, "status": "demo", "detail": "Simulated provider; no live requests."}
                      for provider in ("greenhouse", "lever", "workday", "zoho")]
        elif endpoint == "/api/studio/activity":
            result = [{"id": 1, "provider": "lever", "mode": "demo", "direction": "import", "status": "partial",
                       "created_at": "2026-12-01T12:00:00Z", "summary": "One record needs attention", "created_count": 1, "updated_count": 0, "error": "Record missing an external ID."}]
        else:
            raise AssertionError(f"Unexpected endpoint: {method} {endpoint}")
        return deepcopy(result)

    def post(self, endpoint, payload):
        if endpoint == "/api/studio/sessions/session-a/invite":
            return {"code": "fictional-invitation", "expires_at": "2026-12-12T15:00:00Z"}
        if endpoint == "/api/studio/invitations/claim":
            return {"session_id": "session-a", "message": "Invitation accepted."}
        if endpoint.endswith("/review"):
            self.review = {**payload, "reviewer_id": 1, "reviewer_name": "Recruiter", "reviewed_at": "2026-12-01T12:00:00Z"}
            return self.review
        if endpoint == "/submit-answer":
            session = next(s for s in self.sessions if s["session_id"] == payload["session_id"])
            question = next(q for q in session["questions"] if q["question_id"] == payload["question_id"])
            question["answer"] = payload["answer"]
            if self.fail_evaluation:
                question.update(status="failed", retry_allowed=True, error="Evaluation unavailable. Your answer is saved.")
                return {"status": "failed", "message": "Your answer is saved; retry evaluation.", "retry_allowed": True, "score": 3.0}
            question.update(status="completed", retry_allowed=False, error=None)
            session["answered_questions"] += 1
            session["current_question_id"] = next((q["question_id"] for q in session["questions"] if q["status"] != "completed"), None)
            session["status"] = "completed" if session["current_question_id"] is None else "in_progress"
            return {"status": session["status"], "completed": session["status"] == "completed", "score": 8.0, "feedback": "Never show this to candidates"}
        if endpoint == "/start-interview":
            result = deepcopy(self.sessions[0])
            result.update(session_id="session-new", candidate_id=payload["candidate_id"], role=payload["role"])
            self.sessions.append(result)
            return result
        if endpoint == "/api/studio/candidates":
            result = {"candidate_id": 99, **payload, "applications": [], "ats_source": None}
            self.candidates.append(result)
            return result
        if "/exports/" in endpoint:
            action = endpoint.rsplit("/", 1)[-1]
            self.exports[0]["state"] = "pending" if action in {"approve", "retry"} else "delivered"
            return self.exports[0]
        if "/integrations/" in endpoint:
            return {"status": "partial", "message": "Imported one valid record; one record needs attention.", "created": 1, "updated": 0, "skipped": 0, "failed": 1}
        raise AssertionError(f"Unexpected mutation {endpoint}")


def app(api, role="recruiter", **settings):
    user = {"user_id": 1, "email": "person1@example.test", "role": role, **settings}
    return AppTest.from_function(studio_script, args=(api, user), default_timeout=15).run()


def click_label(ui, label):
    next(button for button in ui.button if button.label == label).click().run()
    assert not ui.exception, ui.exception


def test_local_ai_header_and_saved_simulation_are_distinct():
    api = StudioAPI()
    ui = app(api, studio_mode="demo", studio_evaluation_mode="local")
    assert not ui.exception, ui.exception
    assert any("Local AI" in item.value for item in ui.markdown)
    assert any("without API charges" in item.value and "ATS updates are simulated" in item.value
               for item in ui.caption)
    ui.segmented_control(key="studio_nav").set_value("Reports").run()
    click_label(ui, "Read report")
    assert any("simulated evaluation" in item.value.lower() for item in ui.markdown)
    assert all("Local AI" not in item.value for item in ui.markdown)


def test_local_interview_and_report_badges_follow_saved_evaluator():
    api = StudioAPI()
    api.sessions[0]["evaluation_mode"] = "local"
    api.reports[0]["evaluation_mode"] = "local"
    for role in ("candidate", "recruiter"):
        ui = app(api, role, studio_mode="demo", studio_evaluation_mode="demo")
        assert not ui.exception, ui.exception
        if role == "recruiter":
            ui.segmented_control(key="studio_nav").set_value("Reports").run()
            assert any("Local AI" in item.value for item in ui.markdown)
            click_label(ui, "Read report")
            assert any("original answers" in item.value for item in ui.caption)
        assert any("Local AI" in item.value for item in ui.markdown)
        assert all("simulated evaluation" not in item.value.lower() for item in ui.markdown)


def test_overview_counts_and_candidate_filters_pagination():
    ui = app(StudioAPI())
    assert not ui.exception, ui.exception
    assert [metric.value for metric in ui.metric] == ["10", "1", "1", "1"]
    ui.segmented_control(key="studio_nav").set_value("Candidates").run()
    assert not ui.exception, ui.exception
    assert len([b for b in ui.button if b.label == "View candidate"]) == 6
    ui.selectbox(key="studio_candidate_page").set_value(2).run()
    assert len([b for b in ui.button if b.label == "View candidate"]) == 4
    ui.text_input(key="studio_search").set_value("Candidate 01").run()
    assert not ui.exception, ui.exception
    assert len([b for b in ui.button if b.label == "View candidate"]) == 1
    ui.text_input(key="studio_search").set_value("").run()
    ui.selectbox(key="studio_provider_filter").set_value("lever").run()
    ui.segmented_control(key="studio_candidate_layout").set_value("Table").run()
    assert not ui.exception, ui.exception
    assert len(ui.dataframe[0].value) == 5
    assert set(ui.dataframe[0].value["ATS source"]) == {"lever"}


def test_start_interview_uses_selected_application_and_returns_to_detail():
    api = StudioAPI()
    ui = app(api)
    click_label(ui, "Start interview")
    ui.selectbox(key="studio_start_candidate").set_value(1).run()
    ui.selectbox(key="studio_start_application_1").set_value(12).run()
    next(b for b in ui.button if b.label == "Start interview" and b.key != "studio_open_start").click().run()
    assert not ui.exception, ui.exception
    submitted = next(call for call in api.calls if call[1] == "/start-interview")
    assert submitted[2]["payload"] == {"candidate_id": 1, "ats_application_id": 12, "role": "Team lead"}
    assert ui.segmented_control(key="studio_nav").value == "Candidates"
    assert any("Interview created" in item.value for item in ui.success)


def test_role_filter_and_search_find_secondary_applications():
    ui = app(StudioAPI())
    ui.segmented_control(key="studio_nav").set_value("Candidates").run()
    ui.selectbox(key="studio_role_filter").set_value("Team lead").run()
    ui.text_input(key="studio_search").set_value("Team lead").run()
    assert not ui.exception, ui.exception
    assert [b.key for b in ui.button if b.label == "View candidate"] == ["studio_candidate_1"]
    assert any("Team lead" in c.value and "Data engineer" in c.value for c in ui.caption)


def test_candidate_failure_preserves_answer_resume_and_completion_without_reports():
    api = StudioAPI()
    api.fail_evaluation = True
    ui = app(api, "candidate")
    assert not ui.exception, ui.exception
    assert not ui.segmented_control
    ui.text_area[0].set_value("I measured data quality and wrote a regression test.")
    click_label(ui, "Save answer and continue")
    assert ui.text_area[0].value == "I measured data quality and wrote a regression test."
    assert ui.text_area[0].disabled
    assert any("saved" in item.value.lower() for item in ui.warning)
    # A fresh browser session restores the server-persisted answer, not a cached draft.
    resumed = app(api, "candidate")
    assert resumed.text_area[0].value == ui.text_area[0].value
    api.fail_evaluation = False
    click_label(resumed, "Retry saved answer")
    assert resumed.text_area[0].value == ""
    resumed.text_area[0].set_value("I test happy paths, bad input, and retries.")
    click_label(resumed, "Save answer and continue")
    assert any("Interview complete" in item.value for item in resumed.success)
    assert not resumed.text_area
    assert all("reports" not in endpoint and "exports" not in endpoint for _, endpoint, _ in api.calls)
    assert not any("Never show this to candidates" in item.value for item in [*resumed.markdown, *resumed.text])
    assert not resumed.metric


def test_candidate_blank_answer_never_reaches_backend():
    api = StudioAPI()
    ui = app(api, "candidate")
    ui.text_area[0].set_value("   ")
    click_label(ui, "Save answer and continue")
    assert any("Blank answers" in item.value for item in ui.error)
    assert not any(method == "POST" for method, _, _ in api.calls)


def test_recruiter_facilitated_interview_and_candidate_claim():
    api = StudioAPI()
    ui = app(api)
    ui.segmented_control(key="studio_nav").set_value("Candidates").run()
    ui.text_input(key="studio_search").set_value("Candidate 01").run()
    click_label(ui, "View candidate")
    click_label(ui, "Create invitation code")
    assert ui.code[0].value == "fictional-invitation"
    click_label(ui, "Record interview answers")
    assert not ui.metric and not ui.code
    ui.text_area[0].set_value("A recorded demonstration answer.")
    click_label(ui, "Save answer and continue")
    assert api.sessions[0]["answered_questions"] == 1
    assert not any("Never show" in item.value for item in [*ui.markdown, *ui.text])
    click_label(ui, "Return to interview history")
    assert any(button.label == "Record interview answers" for button in ui.button)
    candidate = app(api, "candidate")
    candidate.text_input(key="studio_invite_code").set_value("fictional-invitation")
    click_label(candidate, "Accept invitation")
    assert any("Invitation accepted" in item.value for item in candidate.success)
    assert candidate.selectbox(key="studio_assigned_session").value == "session-a"
    assert candidate.text_input(key="studio_invite_code").value == ""


def test_report_dates_are_utc_for_offset_and_naive_database_values():
    from frontend.studio import _date
    assert _date("2026-12-12T01:30:00+05:30") == "11 Dec 2026, 20:00 UTC"
    assert _date("2026-12-11T20:00:00") == "11 Dec 2026, 20:00 UTC"


def test_report_uses_server_recommendation_downloads_and_requires_export_consent():
    api = StudioAPI()
    ui = app(api)
    ui.segmented_control(key="studio_nav").set_value("Reports").run()
    click_label(ui, "Read report")
    assert [metric.value for metric in ui.metric] == ["7.0 / 10"]
    assert any("Rejected" in item.value for item in ui.markdown)
    assert ui.button(key="studio_export_approve_21").disabled
    click_label(ui, "Prepare downloads")
    assert len(ui.get("download_button")) == 2
    assert any(endpoint.endswith("/pdf") for _, endpoint, _ in api.calls)
    assert any(endpoint.endswith("/json") for _, endpoint, _ in api.calls)
    ui.checkbox(key="studio_export_consent_21").check().run()
    ui.button(key="studio_export_approve_21").click().run()
    assert not ui.exception, ui.exception
    assert api.exports[0]["state"] == "pending"
    ui.button(key="studio_export_run_21").click().run()
    assert not ui.exception, ui.exception
    assert api.exports[0]["state"] == "delivered"
    ui.selectbox(key="studio_review_decision_report-a").set_value("advance")
    ui.text_area(key="studio_review_note_report-a").set_value("Reviewed the recorded evidence and discussed next steps.")
    click_label(ui, "Save human review")
    assert api.review["decision"] == "advance"
    assert api.reports[0]["recommendation"] == "Rejected"


def test_provider_partial_failure_and_safe_export_retry():
    api = StudioAPI()
    api.exports[0].update(state="failed", mode="demo", last_error="Simulated transport failure")
    ui = app(api)
    ui.segmented_control(key="studio_nav").set_value("Integrations").run()
    assert not ui.exception, ui.exception
    assert len([b for b in ui.button if b.label == "Test connection"]) == 4
    ui.button(key="studio_sync_lever").click().run()
    assert not ui.exception, ui.exception
    assert any("one record needs attention" in item.value for item in ui.warning)
    ui.button(key="studio_export_retry_21").click().run()
    assert not ui.exception, ui.exception
    assert api.exports[0]["state"] == "pending"


def test_account_change_clears_downloads_and_selected_private_record():
    api = StudioAPI()
    ui = app(api, "candidate")
    ui.session_state["studio_download"] = {"report_id": "private", "pdf": b"private"}
    ui.session_state["studio_candidate"] = 999
    ui.session_state["studio_identity"] = (999, "old@example.test", "recruiter")
    ui.run()
    assert not ui.exception, ui.exception
    assert "studio_download" not in ui.session_state
    assert "studio_candidate" not in ui.session_state


def test_expired_evaluation_can_retry_the_locked_answer():
    api = StudioAPI()
    api.sessions[0]["questions"][0].update(status="evaluating", retry_allowed=True, answer="Previously saved answer")
    ui = app(api, "candidate")
    assert not ui.exception, ui.exception
    assert ui.text_area[0].disabled
    retry = next(button for button in ui.button if button.label == "Retry saved answer")
    assert not retry.disabled
    retry.click().run()
    assert not ui.exception, ui.exception
    assert api.sessions[0]["answered_questions"] == 1


def test_workspace_reads_remaining_api_pages_before_computing_counts():
    api = StudioAPI()

    def paginated(method, endpoint, **kwargs):
        if endpoint == "/api/studio/reports":
            return {"items": api.reports, "total": 2}
        if endpoint == "/api/studio/reports?offset=1&limit=200":
            extra = {**api.reports[0], "report_id": "second-report"}
            return {"items": [extra], "total": 2}
        return api(method, endpoint, **kwargs)

    ui = app(paginated)
    assert not ui.exception, ui.exception
    assert [metric.value for metric in ui.metric] == ["10", "1", "2", "1"]
