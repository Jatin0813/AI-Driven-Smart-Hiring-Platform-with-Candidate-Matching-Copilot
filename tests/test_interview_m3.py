"""M3 behavior against isolated synthetic data, including privacy and retry claims."""
from datetime import timedelta
from uuid import uuid4

import pymupdf as fitz
import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.models import Candidate, User
from db import models as ats_models  # noqa: F401 register the shared ATS FK targets
from interview import service
from interview.api import make_router
from interview.config import settings
from interview.models import InterviewLog, InterviewReport, StudioQuestion, now_utc
from interview.reports import calculate_result, render_pdf
from interview.schemas import Evaluation


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mode", "demo")
    monkeypatch.setattr(settings, "question_count", 2)
    monkeypatch.setattr(settings, "selection_threshold", 7.0)
    engine = create_engine(f"sqlite:///{tmp_path / 'studio.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        users = [User(full_name=name, email=f"{name}@example.test", password_hash="unused", role=role)
                 for name, role in [("owner", "recruiter"), ("other", "recruiter"), ("candidate", "candidate"), ("stranger", "candidate")]]
        db.add_all(users)
        db.flush()
        candidate = Candidate(name="Jordan Example", email="jordan@example.test", resume_path="", owner_user_id=users[2].user_id)
        db.add(candidate)
        db.commit()
        yield factory, users, candidate
    engine.dispose()


def evaluation(score=8.0):
    return Evaluation(score=score, feedback="The answer gives an example; explain how the result was verified.", evidence=["Describes an example."])


def test_local_ai_is_pinned_and_never_contacts_cloud(studio, monkeypatch):
    import json
    import requests
    from pydantic import SecretStr
    from interview.config import LOCAL_MODEL
    from interview import evaluator
    factory, users, candidate = studio
    assert settings.evaluation_mode == "demo"
    monkeypatch.setattr(settings, "local_ai_token", SecretStr("test-token"))
    monkeypatch.setattr(settings, "local_ai_port", 12345)
    monkeypatch.setattr(evaluator, "openai_client", lambda: pytest.fail("Unexpected paid API call"))
    calls = []

    def post(self, url, **kwargs):
        assert url == "http://127.0.0.1:12345/v1/chat/completions"
        assert self.trust_env is False and kwargs["allow_redirects"] is False
        assert kwargs["headers"]["Authorization"] == "Bearer test-token"
        prompt = json.loads(kwargs["json"]["messages"][1]["content"])
        assert set(prompt) in ({"role", "count"}, {"role", "question", "answer"})
        calls.append(prompt)
        if len(calls) == 1:
            data = {"questions": ["How do you test SQL?", "What do indexes cost?"]}
        elif len(calls) == 2:
            raise requests.Timeout("Must never show this private network diagnostic")
        else:
            data = {"score": 7.5, "feedback": "Specific example. Explain the result.",
                    "evidence": ["ran a test", "invented quote"]}
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"choices": [{"message": {"content": json.dumps(data)},
                                                    "finish_reason": "stop"}]}).encode()
        return response

    monkeypatch.setattr(requests.Session, "post", post)
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "SQL developer")
        assert record.model == LOCAL_MODEL and record.mode == "demo"
        assert service.session_view(db, record, users[0])["evaluation_mode"] == "local"
        first, second = service.questions_for(db, record.session_id)
        failed = service.submit_answer(db, record, first.question_id, "I ran a test")
        assert failed.answer == "I ran a test" and failed.score is None and failed.status == "failed"
        assert "diagnostic" not in failed.error
        assert service.submit_answer(db, record, first.question_id, failed.answer).evidence == ["ran a test"]
        monkeypatch.setattr(settings, "local_ai_port", 0)
        with pytest.raises(HTTPException, match="original local AI"):
            service.submit_answer(db, record, second.question_id, "Storage")
        monkeypatch.setattr(settings, "local_ai_port", 12345)
        service.submit_answer(db, record, second.question_id, "Storage")
        snapshot = service.finalize(db, record).snapshot
        assert snapshot["evaluation_mode"] == "local" and snapshot["final_score"] == 7.5
        assert not db.scalar(select(func.count()).select_from(ats_models.ExportJob))
        assert len(calls) == 4
        with fitz.open(stream=render_pdf(snapshot), filetype="pdf") as pdf:
            assert "Local AI" in pdf[0].get_text()


def test_local_ai_refuses_bad_questions_and_invalid_scores(monkeypatch):
    from interview import evaluator, question_generator
    from interview.config import LOCAL_MODEL
    monkeypatch.setattr(question_generator, "complete", lambda *a, **k: {"questions": ["How to test?", "How to test?"]})
    with pytest.raises(evaluator.EvaluationUnavailable):
        question_generator.generate_questions("Developer", 2, mode="demo", model=LOCAL_MODEL)
    monkeypatch.setattr(evaluator, "complete", lambda *a, **k: {"score": 20, "feedback": "Invalid result."})
    with pytest.raises(evaluator.EvaluationUnavailable):
        evaluator.evaluate("Why?", "Because", "Analyst", mode="demo", model=LOCAL_MODEL)


def test_local_ai_does_not_replace_saved_demo_evaluation(studio, monkeypatch):
    from pydantic import SecretStr
    from interview import evaluator
    factory, users, candidate = studio
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "Designer")
        monkeypatch.setattr(settings, "local_ai_port", 12345)
        monkeypatch.setattr(settings, "local_ai_token", SecretStr("test-token"))
        monkeypatch.setattr(evaluator, "complete", lambda *a, **k: pytest.fail("Unexpected local call"))
        first = service.questions_for(db, record.session_id)[0]
        result = service.submit_answer(db, record, first.question_id, "I drew a diagram.")
        assert result.status == "evaluated" and result.model == "demo-evidence-v1"
        assert settings.evaluation_mode == "local" and service.session_view(db, record, users[0])["evaluation_mode"] == "demo"


@pytest.mark.parametrize("score", [True, False, float("nan"), float("inf"), float("-inf"), -0.1, 10.1, "8", None])
def test_invalid_evaluation_scores(score):
    with pytest.raises(ValidationError):
        Evaluation(score=score, feedback="Useful evaluation feedback.")


@pytest.mark.parametrize("scores,total", [([], 0), ([], 5), ([7], 2)])
def test_report_rejects_empty_or_incomplete(scores, total):
    with pytest.raises(ValueError):
        calculate_result(scores, total_required=total, threshold=7)


@pytest.mark.parametrize("score,rounded,recommendation", [(7, 7.0, "Rejected"), (7.04, 7.0, "Rejected"), (7.06, 7.1, "Selected"), (0, 0, "Rejected"), (10, 10, "Selected")])
def test_round_then_compare(score, rounded, recommendation):
    result = calculate_result([score] * 5, total_required=5, threshold=7)
    assert result["final_score"] == rounded
    assert result["recommendation"] == recommendation


def test_persistence_duplicate_locked_answers_and_immutable_report(studio):
    factory, users, candidate = studio
    calls = []
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "Software engineer")
        questions = service.questions_for(db, record.session_id)
        with pytest.raises(ValueError):
            service.finalize(db, record)
        with pytest.raises(HTTPException) as out_of_order:
            service.submit_answer(db, record, questions[1].question_id, "An answer")
        assert out_of_order.value.status_code == 409
        def evaluate(question, answer, role, **kwargs):
            calls.append((question, answer))
            return evaluation(7.06)
        first = service.submit_answer(db, record, questions[0].question_id, "My specific example", evaluate_func=evaluate)
        service.submit_answer(db, record, first.question_id, "My specific example", evaluate_func=evaluate)
        assert len(calls) == 1
        with pytest.raises(HTTPException) as changed:
            service.submit_answer(db, record, first.question_id, "Changed answer", evaluate_func=evaluate)
        assert changed.value.status_code == 409
        service.submit_answer(db, record, questions[1].question_id, "Second example", evaluate_func=evaluate)
        report = service.finalize(db, record)
        assert report.final_score == 7.1 and report.recommendation == "Selected"
        assert service.finalize(db, record).report_id == report.report_id
        assert db.scalar(select(func.count()).select_from(InterviewReport)) == 1
        session_id, report_id = record.session_id, report.report_id
        assert db.scalar(select(func.count()).select_from(InterviewLog).where(InterviewLog.event == "evaluation_completed")) == 2
    with factory() as restarted:
        report = restarted.get(InterviewReport, report_id)
        assert report.snapshot["questions"][0]["answer"] == "My specific example"
        assert all(q.status == "evaluated" for q in service.questions_for(restarted, session_id))
        report.snapshot = {**report.snapshot, "final_score": 0}
        with pytest.raises(ValueError, match="immutable"):
            restarted.commit()


def test_failure_retains_answer_and_retry_uses_saved_question(studio):
    factory, users, candidate = studio
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "Analyst")
        first = service.questions_for(db, record.session_id)[0]
        def invalid(*args, **kwargs):
            return {"score": float("nan"), "feedback": "This is invalid model output."}
        result = service.submit_answer(db, record, first.question_id, "Saved answer", evaluate_func=invalid)
        assert result.status == "failed" and result.answer == "Saved answer" and result.score is None
        assert record.status == "failed"
        captured = []
        def valid(question, answer, role, **kwargs):
            captured.append((question, answer))
            return evaluation()
        result = service.submit_answer(db, record, first.question_id, "Saved answer", evaluate_func=valid)
        assert result.status == "evaluated" and result.attempts == 2
        assert captured == [(first.question, "Saved answer")]


def test_claim_prevents_concurrent_model_call_and_expired_claim_can_resume(studio):
    factory, users, candidate = studio
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "Analyst")
        first = service.questions_for(db, record.session_id)[0]
        calls = []
        def evaluate(question, answer, role, **kwargs):
            calls.append(answer)
            with factory() as concurrent:
                other = concurrent.get(type(record), record.session_id)
                outcome = service.submit_answer(concurrent, other, first.question_id, answer,
                                                evaluate_func=lambda *a, **k: pytest.fail("Duplicate model call"))
                assert outcome.status == "evaluating"
            return evaluation()
        service.submit_answer(db, record, first.question_id, "Concurrent answer", evaluate_func=evaluate)
        assert len(calls) == 1
        second = service.questions_for(db, record.session_id)[1]
        second.answer, second.status = "Crash-saved answer", "evaluating"
        second.claim_token, second.lease_until = str(uuid4()), now_utc() - timedelta(seconds=1)
        db.commit()
        service.submit_answer(db, record, second.question_id, second.answer, evaluate_func=lambda *a, **k: evaluation())
        assert second.status == "evaluated" and record.status == "completed"


@pytest.fixture
def studio_api(studio):
    factory, users, candidate = studio
    def database():
        with factory() as db:
            yield db
    def current_user(x_actor: str = Header(default="owner")):
        return next(u for u in users if u.full_name == x_actor)
    def roles(*allowed):
        def dependency(user=Depends(current_user)):
            if user.role not in allowed:
                raise HTTPException(403, "Recruiter only")
            return user
        return dependency
    app = FastAPI()
    app.dependency_overrides[get_db] = database
    app.include_router(make_router(current_user, roles, lambda *args, **kwargs: None))
    with TestClient(app) as client:
        yield client, candidate


def test_api_ownership_question_membership_completion_and_privacy(studio_api):
    client, candidate = studio_api
    created = client.post("/start-interview", json={"candidate_id": candidate.candidate_id, "role": "Engineer"})
    assert created.status_code == 201, created.text
    interview = created.json()
    sid = interview["session_id"]
    candidate_headers = {"X-Actor": "candidate"}
    assert client.get(f"/api/studio/sessions/{sid}", headers={"X-Actor": "stranger"}).status_code == 403
    assert client.get(f"/api/studio/sessions/{sid}", headers={"X-Actor": "other"}).status_code == 403
    assert client.post("/final-report", json={"session_id": sid}).status_code == 409
    assert client.post("/final-report", json={"session_id": sid}, headers=candidate_headers).status_code == 403
    assert client.get("/api/studio/reports", headers=candidate_headers).status_code == 403
    invalid = {"session_id": sid, "question_id": str(uuid4()), "answer": "A valid answer"}
    assert client.post("/submit-answer", json=invalid, headers=candidate_headers).status_code == 404
    invalid["question_id"] = interview["questions"][0]["question_id"]
    invalid["answer"] = "   "
    assert client.post("/submit-answer", json=invalid, headers=candidate_headers).status_code == 422
    detail = client.get(f"/api/studio/sessions/{sid}", headers=candidate_headers).json()
    assert len(detail["questions"]) == 1
    assert "ats_application_id" not in detail
    for question in interview["questions"]:
        result = client.post("/submit-answer", headers=candidate_headers, json={
            "session_id": sid, "question_id": question["question_id"],
            "answer": "I built a project because tests validated the result and improved reliability."})
        assert result.status_code == 200, result.text
        assert not {"score", "feedback", "report_id", "recommendation", "ats_application_id"}.intersection(result.json())
    assert result.json()["completed"] is True
    report = client.post("/final-report", json={"session_id": sid}).json()
    rid = report["report_id"]
    for suffix in ["", "/pdf", "/json"]:
        assert client.get(f"/api/studio/reports/{rid}{suffix}", headers=candidate_headers).status_code == 403
        assert client.get(f"/api/studio/reports/{rid}{suffix}", headers={"X-Actor": "other"}).status_code == 403
    downloaded = client.get(f"/api/studio/reports/{rid}/json")
    assert downloaded.json() == report
    pdf = client.get(f"/api/studio/reports/{rid}/pdf")
    assert pdf.content.startswith(b"%PDF-")
    with fitz.open(stream=pdf.content, filetype="pdf") as document:
        text = " ".join(page.get_text() for page in document)
        assert report["recommendation"] in text and f"{report['final_score']:.1f}" in text


def test_pdf_contains_full_long_answer_and_last_page(studio):
    factory, users, candidate = studio
    with factory() as db:
        record = service.create_session(db, candidate, users[0].user_id, "Engineer")
        record.candidate_name = "Zoë García 李安"
        db.commit()
        long_answer = (("I built a project, compared alternatives and tested the result. " * 350)
                       + "X" * 1200 + "TOKENEND UNIQUE END OF FULL ANSWER")
        for question in service.questions_for(db, record.session_id):
            service.submit_answer(db, record, question.question_id, long_answer, evaluate_func=lambda *a, **k: evaluation())
        report = service.finalize(db, record)
        with fitz.open(stream=render_pdf(report.snapshot), filetype="pdf") as document:
            text = " ".join(page.get_text() for page in document)
            assert len(document) > 2
            assert "Zoë García 李安" in text and text.count("TOKENEND") == 2
            assert text.count("X") >= 2400
            assert " ".join(text.split()).count("UNIQUE END OF FULL ANSWER") == 2
            assert f"Page {len(document)} of {len(document)}" in text


def test_report_outbox_transaction_and_report_survives_delivery_failure(studio):
    factory, users, candidate = studio
    with factory() as db:
        mapping = ats_models.ATSCandidate(candidate_id=candidate.candidate_id, owner_user_id=users[0].user_id,
                                          provider="lever", mode="demo", external_id="person-1")
        db.add(mapping)
        db.flush()
        target = ats_models.ATSApplication(ats_candidate_id=mapping.id, owner_user_id=users[0].user_id,
                                           provider="lever", mode="demo", external_id="application-1", role="Engineer")
        db.add(target)
        db.commit()
        record = service.create_session(db, candidate, users[0].user_id, "Engineer", target.application_id)
        for question in service.questions_for(db, record.session_id):
            question.answer, question.status, question.score = "Concrete example", "evaluated", 8.0
            question.feedback, question.evidence = "A specific example with verification.", ["Concrete example"]
            question.evaluation_id, question.evaluated_at = str(uuid4()), now_utc()
            question.model, question.rubric_version = record.model, record.rubric_version
        db.commit()
        def unavailable(*args):
            raise RuntimeError("Local outbox unavailable")
        with pytest.raises(RuntimeError):
            service.finalize(db, record, export_creator=unavailable)
        assert db.scalar(select(func.count()).select_from(InterviewReport)) == 0
        assert db.scalar(select(func.count()).select_from(ats_models.ExportJob)) == 0
        assert all(q.status == "evaluated" for q in service.questions_for(db, record.session_id))
        report = service.finalize(db, record)
        job = db.scalar(select(ats_models.ExportJob))
        assert job.report_id == report.report_id and job.state == "pending"
        assert job.recommendation == report.recommendation
        job.state, job.last_error = "failed", "Simulated provider outage"
        db.commit()
        assert service.finalize(db, record).snapshot == report.snapshot
        assert db.scalar(select(func.count()).select_from(ats_models.ExportJob)) == 1
        assert render_pdf(report.snapshot).startswith(b"%PDF-")


def test_live_mode_never_silently_falls_back(studio, monkeypatch):
    from pydantic import SecretStr
    from interview.evaluator import EvaluationUnavailable, evaluate
    from interview.question_generator import generate_questions
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))
    with pytest.raises(EvaluationUnavailable, match="STUDIO_OPENAI_API_KEY"):
        evaluate("Explain testing", "I tested the example", "Engineer", mode="live", model="test")
    with pytest.raises(EvaluationUnavailable, match="STUDIO_OPENAI_API_KEY"):
        generate_questions("Engineer", 5, mode="live", model="test")


def test_private_reviewer_decision_keeps_report_unchanged(studio_api):
    client, candidate = studio_api
    session = client.post("/start-interview", json={"candidate_id": candidate.candidate_id, "role": "Engineer"}).json()
    for question in session["questions"]:
        response = client.post("/submit-answer", json={"session_id": session["session_id"],
                                "question_id": question["question_id"], "answer": "I asked a colleague."})
        assert response.status_code == 200, response.text
    original = client.post("/final-report", json={"session_id": session["session_id"]}).json()
    assert original["recommendation"] == "Rejected"
    path = f"/api/studio/reports/{original['report_id']}/review"
    assert client.get(path).json() is None
    body = {"decision": "advance", "note": "Invite the candidate to a work sample review."}
    for actor in ("candidate", "other"):
        assert client.get(path, headers={"X-Actor": actor}).status_code == 403
        assert client.post(path, headers={"X-Actor": actor}, json=body).status_code == 403
    assert client.post(path, json={**body, "note": "        "}).status_code == 422
    assert client.post(path, json={**body, "reviewer_id": 999}).status_code == 422
    review = client.post(path, json=body).json()
    assert review["reviewer_name"] == "owner" and review["decision"] == "advance"
    assert client.post(path, json=body).json() == review == client.get(path).json()
    changed = client.post(path, json={**body, "decision": "hold"}).json()
    assert changed["review_id"] != review["review_id"]
    assert client.get(path).json() == changed
    assert client.get(f"/api/studio/reports/{original['report_id']}/json").json() == original


def test_demo_server_cannot_resume_live_evaluation(studio, monkeypatch):
    factory, users, candidate = studio
    with factory() as db:
        session = service.create_session(db, candidate, users[0].user_id, "Analyst")
        session.mode = "live"
        db.commit()
        first = service.questions_for(db, session.session_id)[0]
        with pytest.raises(HTTPException) as error:
            service.submit_answer(db, session, first.question_id, "Answer",
                                  evaluate_func=lambda *a, **k: pytest.fail("Live call in demo mode"))
        assert error.value.status_code == 409 and first.answer is None
