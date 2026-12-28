"""M3 integration: real persistence and HTTP routes, simulated external delivery."""
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, func

from app.core.database import SessionLocal
from db.models import ATSCandidate, ATSApplication, ExportJob, InterviewInvitation, now
from ats import ATSClientError
from ats.workflow import run_export, import_candidates, run_pending
from interview.config import settings
from scripts.seed_studio_demo import STRONG_ANSWER


def account(client, role="recruiter"):
    response = client.post("/api/auth/register", json={"full_name": "Synthetic Studio User",
        "email": f"studio-{uuid4().hex}@example.test", "password": "Synthetic-Password-123", "role": role})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}, response.json()["user"]


def import_and_finish(client, auth, provider="lever"):
    first = client.post(f"/api/studio/integrations/{provider}/sync", headers=auth)
    assert first.status_code == 200, first.text
    assert first.json()["created_count"] == 3
    second = client.post(f"/api/studio/integrations/{provider}/sync", headers=auth)
    assert second.json()["created_count"] == 0
    assert second.json()["updated_count"] == 3
    candidates = client.get("/api/studio/candidates", headers=auth).json()
    person = next(c for c in candidates if len(c["applications"]) == 2)
    target = person["applications"][0]
    response = client.post("/start-interview", headers=auth, json={"candidate_id": person["candidate_id"],
        "role": target["role"], "ats_application_id": target["id"]})
    assert response.status_code == 201, response.text
    session = response.json()
    assert client.post("/final-report", headers=auth, json={"session_id": session["session_id"]}).status_code == 409
    for question in session["questions"]:
        data = {"session_id": session["session_id"], "question_id": question["question_id"], "answer": STRONG_ANSWER}
        answer = client.post("/submit-answer", headers=auth, json=data)
        assert answer.status_code == 200, answer.text
    report = client.post("/final-report", headers=auth, json={"session_id": session["session_id"]}).json()
    assert report["recommendation"] == "Selected"
    summaries = client.get("/api/studio/reports", headers=auth).json()["items"]
    summary = next(item for item in summaries if item["report_id"] == report["report_id"])
    assert "questions" not in summary and summary["final_score"] == report["final_score"]
    assert summary["recommendation"] == report["recommendation"]
    saved = client.get("/api/studio/sessions", headers=auth).json()["items"]
    assert any(item["report_id"] == report["report_id"] and item["answered_questions"] == 5 for item in saved)
    assert client.post("/final-report", headers=auth, json={"session_id": session["session_id"]}).json() == report
    return report, person, target


def test_report_import_export_failure_retry_and_no_duplicate_delivery(client):
    auth, user = account(client)
    report, person, target = import_and_finish(client, auth)
    exports = client.get("/api/studio/exports", headers=auth).json()
    assert len(exports) == 1
    job_id = exports[0]["id"]
    assert exports[0]["application_id"] == target["id"]
    with SessionLocal() as db:
        job = db.get(ExportJob, job_id)
        job.simulate_failure_once = True
        db.commit()
    failed = client.post(f"/api/studio/exports/{job_id}/run", headers=auth).json()
    assert failed["state"] == "failed"
    pdf = client.get(f"/api/studio/reports/{report['report_id']}/pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/studio/reports/{report['report_id']}", headers=auth).json() == report
    assert client.post(f"/api/studio/exports/{job_id}/retry", headers=auth).json()["state"] == "pending"
    delivered = client.post(f"/api/studio/exports/{job_id}/run", headers=auth).json()
    assert delivered["state"] == "delivered" and delivered["attempts"] == 2
    assert delivered["completed_at"] and delivered["last_attempt_at"]
    assert client.post(f"/api/studio/exports/{job_id}/run", headers=auth).json()["attempts"] == 2
    stranger, _ = account(client)
    assert client.post(f"/api/studio/exports/{job_id}/retry", headers=stranger).status_code == 404
    denied = client.post("/start-interview", headers=stranger, json={"candidate_id": person["candidate_id"], "role": "Other role", "ats_application_id": target["id"]})
    assert denied.status_code == 404
    candidate, _ = account(client, "candidate")
    assert client.get("/api/studio/exports", headers=candidate).status_code == 403
    assert client.get(f"/api/studio/reports/{report['report_id']}/pdf", headers=candidate).status_code == 403


def test_outbox_approval_concurrency_and_ambiguous_reconciliation(client, monkeypatch):
    import ats
    from ats.demo import DemoATSClient
    from interview import evaluator, question_generator

    class SyntheticLiveAdapter(DemoATSClient):
        mode = "live"

    monkeypatch.setattr(settings, "mode", "live")
    monkeypatch.setattr(ats, "get_client", lambda provider, mode: SyntheticLiveAdapter(provider))
    monkeypatch.setattr(question_generator, "generate_questions", lambda role, count, **kw:
                        [f"Describe an example for {role} in scenario {i}." for i in range(count)])
    monkeypatch.setattr(evaluator, "evaluate", lambda q, answer, role, **kwargs:
                        evaluator.demo_evaluate(q, answer, role))
    auth, recruiter = account(client)
    assert client.post("/api/studio/integrations/greenhouse/sync", headers=auth).status_code == 403
    monkeypatch.setattr(settings, "live_staff_ids", [recruiter["user_id"]])
    report, _, _ = import_and_finish(client, auth, "greenhouse")
    job_id = client.get("/api/studio/exports", headers=auth).json()[0]["id"]
    class FakeClient:
        writes = 0
        checks = 0
        def export_outcome(self, application_id, recommendation, operation_id):
            self.writes += 1
            with SessionLocal() as concurrent:
                other = run_export(concurrent, job_id, self)
                assert other.state == "in_progress"
            raise ATSClientError("timeout", "Safe timeout.", ambiguous=True)
        def reconcile_export(self, *args):
            self.checks += 1
            if self.checks == 1:
                raise ATSClientError("read_failed", "Unable to check the earlier write.")
            return None
    fake = FakeClient()
    with SessionLocal() as db:
        job = db.get(ExportJob, job_id)
        assert job.mode == "live" and job.state == "awaiting_approval"
        assert run_pending(db) == 0
        assert run_export(db, job_id, fake).state == "awaiting_approval"
        assert fake.writes == 0
    monkeypatch.setattr(settings, "mode", "demo")
    assert client.post(f"/api/studio/exports/{job_id}/approve", headers=auth).status_code == 409
    monkeypatch.setattr(settings, "mode", "live")
    assert client.post(f"/api/studio/exports/{job_id}/approve", headers=auth).json()["state"] == "pending"
    with SessionLocal() as db:
        assert run_export(db, job_id, fake).state == "uncertain"
        assert fake.writes == 1
        assert fake.checks == 0
        assert run_export(db, job_id, fake).state == "uncertain"
        assert fake.writes == 1
        assert fake.checks == 1
        job = db.get(ExportJob, job_id)
        job.state, job.lease_until = "in_progress", now() - timedelta(seconds=1)
        db.commit()
        assert run_export(db, job_id, fake).state == "uncertain"
        assert fake.writes == 1
        assert fake.checks == 2


def test_mode_conflicts_and_changed_role_preserve_report(client):
    auth, _ = account(client)
    for action in ("test", "sync"):
        response = client.post(f"/api/studio/integrations/greenhouse/{action}", headers=auth, json={"mode": "live"})
        assert response.status_code == 409
    client.post("/api/studio/integrations/greenhouse/sync", headers=auth)
    person = client.get("/api/studio/candidates", headers=auth).json()[0]
    target = person["applications"][0]
    data = {"candidate_id": person["candidate_id"], "role": "Unrelated job", "ats_application_id": target["id"]}
    assert client.post("/start-interview", headers=auth, json=data).status_code == 422
    data["role"] = target["role"]
    session = client.post("/start-interview", headers=auth, json=data).json()
    with SessionLocal() as db:
        db.get(ATSApplication, target["id"]).role = "Product manager"
        db.commit()
    for question in session["questions"]:
        response = client.post("/submit-answer", headers=auth, json={"session_id": session["session_id"],
            "question_id": question["question_id"], "answer": STRONG_ANSWER})
        assert response.status_code == 200
    assert response.json()["completed"]
    report = client.get(f"/api/studio/reports/{response.json()['report_id']}", headers=auth).json()
    assert report["role"] == target["role"]
    export = client.get("/api/studio/exports", headers=auth).json()[0]
    assert export["state"] == "blocked" and export["last_error"]
    assert client.post(f"/api/studio/exports/{export['id']}/retry", headers=auth).status_code == 409
    assert client.post(f"/api/studio/exports/{export['id']}/run", headers=auth).json()["attempts"] == 0


def test_stale_target_does_not_reach_provider_and_last_connection_result_is_scoped(client, monkeypatch):
    auth, recruiter = account(client)
    path = "/api/studio/integrations"

    def workday_status():
        result = client.get(path, headers=auth)
        return next(row for row in result.json() if row["provider"] == "workday")

    assert workday_status()["connection_status"] == "Not tested"
    assert client.post(f"{path}/workday/test", headers=auth, json={}).status_code == 200
    assert workday_status()["connection_status"] == "Demo tested"
    report, _, target = import_and_finish(client, auth, "workday")
    assert workday_status()["last_sync"]
    with SessionLocal() as db:
        job = db.scalar(select(ExportJob).where(ExportJob.report_id == report["report_id"]))
        db.get(ATSApplication, target["id"]).role = "Different role after approval"
        db.commit()
        result = run_export(db, job.id)
        assert result.state == "blocked" and result.attempts == 0
    monkeypatch.setattr(settings, "mode", "live")
    monkeypatch.setattr(settings, "live_staff_ids", [recruiter["user_id"]])
    assert workday_status()["connection_status"] == "Not tested"
    assert client.post(f"{path}/workday/test", headers=auth, json={}).status_code == 422
    assert workday_status()["connection_status"] == "Test failed"
    assert workday_status()["last_sync"] is None


def test_invitation_rotation_expiry_matching_login_and_single_use(client):
    auth, _ = account(client)
    stranger, _ = account(client)
    candidate, user = account(client, "candidate")
    other, _ = account(client, "candidate")
    form = {"name": "Fictional candidate", "email": user["email"], "role": "Data analyst"}
    profile = client.post("/api/studio/candidates", headers=auth, json=form).json()
    assert not profile["linked"]
    cid = profile["candidate_id"]
    assert client.patch(f"/api/studio/candidates/{cid}", headers=stranger, json=form).status_code == 404
    session = client.post("/start-interview", headers=auth, json={"candidate_id": cid, "role": form["role"]}).json()
    sid = session["session_id"]
    invite = f"/api/studio/sessions/{sid}/invite"
    claim = "/api/studio/invitations/claim"
    assert client.post(invite, headers=stranger).status_code == 403
    assert client.post(invite, headers=candidate).status_code == 403
    assert client.get(f"/api/studio/sessions/{sid}", headers=candidate).status_code == 403
    expired = client.post(invite, headers=auth).json()["code"]
    with SessionLocal() as db:
        invitation = db.get(InterviewInvitation, sid)
        assert invitation.code_digest != expired
        invitation.expires_at = now() - timedelta(seconds=5)
        db.commit()
    assert client.post(claim, headers=candidate, json={"code": expired}).status_code == 409
    stale = client.post(invite, headers=auth).json()["code"]
    code = client.post(invite, headers=auth).json()["code"]
    assert client.post(claim, headers=candidate, json={"code": stale}).status_code == 409
    assert client.post(claim, headers=other, json={"code": code}).status_code == 409
    assert client.post(claim, headers=candidate, json={"code": code}).json()["session_id"] == sid
    assert client.post(claim, headers=candidate, json={"code": code}).status_code == 409
    assert client.post(invite, headers=auth).status_code == 409
    assert client.get(f"/api/studio/sessions/{sid}", headers=candidate).status_code == 200
    assert client.get(f"/api/studio/sessions/{sid}", headers=other).status_code == 403
    assert client.get(f"/api/studio/candidates/{cid}", headers=auth).json()["linked"]
    assert client.patch(f"/api/studio/candidates/{cid}", headers=auth, json=form).status_code == 403


def test_partial_import_does_not_erase_valid_records(client):
    auth, user = account(client)
    from app.models import User
    class PartialClient:
        def list_candidates(self):
            yield {"external_id": "valid", "name": "Fictional One", "applications": []}
            yield {"external_id": "", "name": "Invalid", "applications": []}
            raise ATSClientError("timeout", "Import interrupted safely.")
    with SessionLocal() as db:
        event = import_candidates(db, db.get(User, user["user_id"]), "lever", "demo", PartialClient())
        assert event.status == "partial" and event.created_count == 1
        assert event.details["failed_count"] == 1
        assert db.scalar(select(func.count()).select_from(ATSCandidate).where(ATSCandidate.owner_user_id == user["user_id"])) == 1


def test_http_limits_ids_and_cors(client, monkeypatch):
    response = client.get("/health", headers={"Origin": "http://localhost:8501"})
    assert response.headers["X-Request-ID"]
    assert response.headers["access-control-allow-origin"] == "http://localhost:8501"
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://untrusted.example"}).headers
    assert client.post("/start-interview", headers={"Content-Length": str(50 * 1024 * 1024)}).status_code == 413
    monkeypatch.setenv("HTTP_RATE_LIMIT_PER_MINUTE", "1")
    identity = {"Authorization": "Bearer synthetic-limit-test"}
    client.post("/start-interview", json={}, headers=identity)
    assert client.post("/start-interview", json={}, headers=identity).status_code == 429


def test_profile_removal_blocks_delivery_and_retains_finalized_evidence(client):
    auth, _ = account(client)
    report, person, _ = import_and_finish(client, auth, "zoho")
    moderator = client.post("/api/auth/register", json={"full_name": "Demo Moderator",
        "email": f"review-{uuid4().hex}@example.test", "password": "Synthetic-Password-123",
        "role": "hr_manager", "invite_code": "test-only-invite-code"}).json()
    headers = {"Authorization": f"Bearer {moderator['access_token']}"}
    response = client.delete(f"/api/candidates/{person['candidate_id']}", headers=headers)
    assert response.status_code == 200, response.text
    job = client.get("/api/studio/exports", headers=auth).json()[0]
    assert job["state"] == "blocked" and job["application_id"] is None
    assert client.post(f"/api/studio/exports/{job['id']}/run", headers=auth).json()["attempts"] == 0
    assert client.get(f"/api/studio/reports/{report['report_id']}", headers=auth).json() == report
