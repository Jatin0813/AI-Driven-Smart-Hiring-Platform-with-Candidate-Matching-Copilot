"""Transactional interview lifecycle; evaluation claims survive worker restarts."""
from datetime import timedelta, timezone
from typing import Callable

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Candidate, User
from interview import evaluator, question_generator
from interview.config import evaluation_mode, settings
from interview.models import InterviewLog, InterviewReport, StudioQuestion, StudioSession, new_id, now_utc
from interview.reports import build_snapshot
from interview.schemas import Evaluation


def questions_for(db: Session, session_id: str) -> list[StudioQuestion]:
    return list(db.scalars(select(StudioQuestion).where(StudioQuestion.session_id == session_id)
                          .order_by(StudioQuestion.position).execution_options(populate_existing=True)))


def audit(db: Session, session: StudioSession, event: str, question: StudioQuestion | None = None, **details):
    db.add(InterviewLog(candidate_id=session.candidate_id, session_id=session.session_id,
                        question_id=question.question_id if question else None,
                        evaluation_id=question.evaluation_id if question else None,
                        event=event, details=details))


def create_session(db: Session, candidate: Candidate, recruiter_id: int, role: str,
                   ats_application_id: int | None = None) -> StudioSession:
    mode = settings.mode
    model = settings.interview_model
    questions = question_generator.generate_questions(role, settings.question_count, mode=mode, model=model)
    record = StudioSession(session_id=new_id(), candidate_id=candidate.candidate_id,
                           candidate_name=candidate.name or "Candidate", recruiter_id=recruiter_id,
                           ats_application_id=ats_application_id, role=role, mode=mode, model=model,
                           rubric_version=settings.rubric_version, selection_threshold=settings.selection_threshold,
                           total_questions=len(questions), status="not_started")
    db.add(record)
    db.flush()
    for position, text in enumerate(questions, 1):
        db.add(StudioQuestion(session_id=record.session_id, position=position, question=text))
    audit(db, record, "session_created", total_questions=len(questions), mode=mode)
    db.commit()
    return record


def access_session(db: Session, session_id: str, user: User, *, recruiter_only: bool = False) -> StudioSession:
    session = db.get(StudioSession, session_id)
    if not session:
        raise HTTPException(404, "Interview session not found.")
    if user.role == "hr_manager":
        return session
    if user.role == "recruiter" and session.recruiter_id == user.user_id:
        return session
    if not recruiter_only and user.role == "candidate" and session.candidate_id:
        candidate = db.get(Candidate, session.candidate_id)
        if candidate and candidate.owner_user_id == user.user_id:
            return session
    raise HTTPException(403, "This interview is not assigned to your account.")


def session_view(db: Session, session: StudioSession, user: User, *, include_questions: bool = True) -> dict:
    questions = questions_for(db, session.session_id)
    answered = sum(q.status == "evaluated" for q in questions)
    current = next((q for q in questions if q.status != "evaluated"), None)
    result = {"session_id": session.session_id, "candidate_id": session.candidate_id,
              "candidate": session.candidate_name, "role": session.role, "status": session.status,
              "mode": session.mode, "evaluation_mode": evaluation_mode(session.mode, session.model),
              "total_questions": session.total_questions,
              "answered_questions": answered, "current_question_id": current.question_id if current else None,
              "created_at": session.created_at, "completed_at": session.completed_at}
    privileged = user.role in {"recruiter", "hr_manager"}
    if privileged:
        report = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
        result.update(ats_application_id=session.ats_application_id, report_id=report.report_id if report else None,
                      final_score=report.final_score if report else None, recommendation=report.recommendation if report else None)
    if include_questions:
        rows = []
        for q in questions:
            # Keep future questions hidden from the candidate until prior answers are accepted.
            if not privileged and current and q.position > current.position:
                continue
            row = {"question_id": q.question_id, "position": q.position, "question": q.question,
                   "answer": q.answer, "status": q.status, "error": q.error,
                   "retry_allowed": q.status == "failed" or lease_expired(q)}
            if privileged:
                row.update(score=q.score, feedback=q.feedback, evidence=q.evidence)
            rows.append(row)
        result["questions"] = rows
    return result


def lease_expired(question: StudioQuestion) -> bool:
    if question.status != "evaluating" or question.lease_until is None:
        return False
    expires = question.lease_until
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return expires <= now_utc()


def finalize(db: Session, session: StudioSession, *, export_creator: Callable | None = None) -> InterviewReport:
    existing = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
    if existing:
        return existing
    # The write serializes SQLite finalizers; FOR UPDATE also locks on PostgreSQL.
    db.execute(update(StudioSession).where(StudioSession.session_id == session.session_id).values(updated_at=now_utc()))
    db.refresh(session)
    existing = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
    if existing:
        db.commit()
        return existing
    try:
        report_id = new_id()
        snapshot = build_snapshot(session, questions_for(db, session.session_id), report_id)
        report = InterviewReport(report_id=report_id, session_id=session.session_id,
                                 candidate_id=session.candidate_id, snapshot=snapshot)
        db.add(report)
        db.flush()
        if session.ats_application_id is not None:
            if export_creator is None:
                from ats.workflow import create_export
                export_creator = create_export
            export_creator(db, report, session)
        session.status = "completed"
        session.completed_at = now_utc()
        audit(db, session, "report_finalized", report_id=report_id,
              recommendation=snapshot["recommendation"], final_score=snapshot["final_score"])
        db.commit()
        return report
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
        if existing:
            return existing
        raise
    except Exception:
        db.rollback()
        raise


def submit_answer(db: Session, session: StudioSession, question_id: str, answer: str,
                  *, evaluate_func: Callable | None = None) -> StudioQuestion:
    answer = answer.strip()
    if not answer or len(answer) > 30000:
        raise HTTPException(422, "Write an answer of 1 to 30,000 characters.")
    db.refresh(session)
    question = db.get(StudioQuestion, question_id, populate_existing=True)
    if question is None or question.session_id != session.session_id:
        raise HTTPException(404, "Question does not belong to this interview.")
    if question.answer is not None and question.answer != answer:
        raise HTTPException(409, "This answer is already saved and locked. Retry the same answer, or start a new interview.")
    if question.status == "evaluated":
        if all(q.status == "evaluated" for q in questions_for(db, session.session_id)):
            finalize(db, session)
        return question
    if session.status == "completed":
        raise HTTPException(409, "The interview is already completed.")
    if session.mode != settings.mode:
        raise HTTPException(409, "This interview belongs to a different evaluation mode. Ask the recruiter to reopen it in its original mode.")
    if evaluation_mode(session.mode, session.model) == "local" and session.model != settings.interview_model:
        raise HTTPException(409, "This interview requires its original local AI model. Restart My Project with local AI enabled.")
    current = next((q for q in questions_for(db, session.session_id) if q.status != "evaluated"), None)
    if current is None or current.question_id != question_id:
        raise HTTPException(409, "Complete the current question before submitting another answer.")
    token = new_id()
    now = now_utc()
    eligible = or_(StudioQuestion.status.in_(["pending", "failed"]),
                   and_(StudioQuestion.status == "evaluating", StudioQuestion.lease_until <= now))
    claim = db.execute(update(StudioQuestion).where(
        StudioQuestion.question_id == question_id, eligible,
        or_(StudioQuestion.answer.is_(None), StudioQuestion.answer == answer),
    ).execution_options(synchronize_session=False).values(answer=answer, answered_at=question.answered_at or now, status="evaluating",
             claim_token=token, lease_until=now + timedelta(seconds=settings.evaluation_lease_seconds),
             attempts=StudioQuestion.attempts + 1, error=None))
    if claim.rowcount != 1:
        db.rollback()
        db.refresh(question)
        if question.answer != answer:
            raise HTTPException(409, "Another request saved a different answer. Reload the interview.")
        return question
    db.refresh(question)
    session.status = "evaluating"
    audit(db, session, "answer_saved", question, attempt=question.attempts)
    # Durable before the network call: a model timeout never discards an accepted answer.
    db.commit()
    db.refresh(question)
    try:
        function = evaluate_func or evaluator.evaluate
        evaluation = Evaluation.model_validate(function(question.question, question.answer, session.role,
                                                        mode=session.mode, model=session.model))
    except Exception as exc:
        safe_error = (str(exc) if isinstance(exc, evaluator.EvaluationUnavailable) else
                      "Evaluation failed or returned invalid data. Your saved answer can be retried.")
        result = db.execute(update(StudioQuestion).where(StudioQuestion.question_id == question_id,
                            StudioQuestion.claim_token == token).values(status="failed", error=safe_error[:500],
                            claim_token=None, lease_until=None))
        if result.rowcount:
            session.status = "failed"
            audit(db, session, "evaluation_failed", question, reason="evaluation_unavailable")
        db.commit()
        db.refresh(question)
        return question
    evaluation_id = new_id()
    result = db.execute(update(StudioQuestion).where(StudioQuestion.question_id == question_id,
                        StudioQuestion.claim_token == token).values(
                        status="evaluated", score=evaluation.score, feedback=evaluation.feedback,
                        evidence=evaluation.evidence, evaluation_id=evaluation_id, model=session.model,
                        rubric_version=session.rubric_version, evaluated_at=now_utc(),
                        claim_token=None, lease_until=None, error=None))
    if result.rowcount:
        db.refresh(question)
        session.status = "in_progress"
        audit(db, session, "evaluation_completed", question, model=session.model, rubric_version=session.rubric_version)
    db.commit()
    db.refresh(question)
    if all(q.status == "evaluated" for q in questions_for(db, session.session_id)):
        finalize(db, session)
    return question


def acknowledgement(db: Session, session: StudioSession, question: StudioQuestion, user: User) -> dict:
    db.refresh(session)
    answered = sum(q.status == "evaluated" for q in questions_for(db, session.session_id))
    completed = session.status == "completed"
    message = ("Interview completed. Your responses have been saved for the recruiting team." if completed else
               "Your answer is saved; evaluation failed. Retry this saved answer." if question.status == "failed" else
               "Your answer is saved and is being evaluated." if question.status == "evaluating" else
               "Your answer is saved. Continue to the next question.")
    result = {"session_id": session.session_id, "question_id": question.question_id,
              "status": "completed" if completed else question.status, "answered_questions": answered,
              "total_questions": session.total_questions, "completed": completed,
              "retry_allowed": question.status == "failed" or lease_expired(question), "message": message}
    if user.role in {"recruiter", "hr_manager"}:
        report = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
        result.update(score=question.score, feedback=question.feedback, report_id=report.report_id if report else None)
    return result
