"""Synchronous authenticated routes; blocking model calls stay off the event loop."""
import json
from datetime import timezone
from typing import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Candidate, User
from interview import service
from interview.config import evaluation_mode
from interview.evaluator import EvaluationUnavailable
from interview.models import InterviewReport, ReportReview, StudioQuestion, StudioSession
from interview.reports import render_pdf
from interview.schemas import CandidateAcknowledgement, FinalReportRequest, HumanReviewRequest, RecruiterAcknowledgement, StartInterview, SubmitAnswer


def make_router(current_user: Callable, require_roles: Callable, validate_start: Callable | None = None) -> APIRouter:
    router = APIRouter(tags=["Interview Studio"])
    recruiter = require_roles("recruiter", "hr_manager")

    @router.post("/start-interview", status_code=201)
    def start_interview(data: StartInterview, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        candidate = db.get(Candidate, data.candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate profile not found.")
        if validate_start:
            validate_start(db, user, candidate, data.ats_application_id, role=data.role)
        else:
            from app.main import check_recruiter_profile
            check_recruiter_profile(user, candidate.candidate_id, db)
            if data.ats_application_id is not None:
                raise HTTPException(422, "ATS relationship validation is unavailable.")
        try:
            record = service.create_session(db, candidate, user.user_id, data.role, data.ats_application_id)
        except EvaluationUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        return service.session_view(db, record, user)

    @router.post("/submit-answer", response_model=CandidateAcknowledgement | RecruiterAcknowledgement)
    def submit_answer(data: SubmitAnswer, user: User = Depends(current_user), db: Session = Depends(get_db)):
        session = service.access_session(db, str(data.session_id), user)
        question = service.submit_answer(db, session, str(data.question_id), data.answer)
        result = service.acknowledgement(db, session, question, user)
        # Explicit response model per actor: candidates can never inherit privileged defaults.
        model = RecruiterAcknowledgement if user.role in {"recruiter", "hr_manager"} else CandidateAcknowledgement
        return JSONResponse(model.model_validate(result).model_dump())

    @router.post("/final-report")
    def final_report(data: FinalReportRequest, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        session = service.access_session(db, str(data.session_id), user, recruiter_only=True)
        try:
            return service.finalize(db, session).snapshot
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("/api/studio/sessions")
    def sessions(user: User = Depends(current_user), db: Session = Depends(get_db),
                 limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0)):
        query = select(StudioSession)
        if user.role == "candidate":
            query = query.join(Candidate, Candidate.candidate_id == StudioSession.candidate_id).where(Candidate.owner_user_id == user.user_id)
        elif user.role == "recruiter":
            query = query.where(StudioSession.recruiter_id == user.user_id)
        elif user.role != "hr_manager":
            raise HTTPException(403, "Your account cannot access interviews.")
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        rows = db.scalars(query.order_by(StudioSession.created_at.desc(), StudioSession.session_id)
                          .offset(offset).limit(limit)).all()
        # The list needs progress, never answer text. Batch the lookups for the page.
        ids = [row.session_id for row in rows]
        progress = {sid: {"answered_questions": 0, "current_question_id": None} for sid in ids}
        for sid, qid, state in db.execute(select(StudioQuestion.session_id, StudioQuestion.question_id,
                StudioQuestion.status).where(StudioQuestion.session_id.in_(ids)).order_by(StudioQuestion.position)):
            if state == "evaluated":
                progress[sid]["answered_questions"] += 1
            elif progress[sid]["current_question_id"] is None:
                progress[sid]["current_question_id"] = qid
        summaries = {}
        if user.role != "candidate":
            for sid, rid, score, decision in db.execute(select(
                InterviewReport.session_id, InterviewReport.report_id,
                InterviewReport.snapshot["final_score"].as_float(),
                InterviewReport.snapshot["recommendation"].as_string()
            ).where(InterviewReport.session_id.in_(ids))):
                summaries[sid] = (rid, score, decision)
        items = []
        for row in rows:
            item = {key: getattr(row, key) for key in ("session_id", "candidate_id", "role", "status",
                    "mode", "total_questions", "created_at", "completed_at")}
            item.update(candidate=row.candidate_name, evaluation_mode=evaluation_mode(row.mode, row.model),
                        **progress[row.session_id])
            if user.role != "candidate":
                rid, score, decision = summaries.get(row.session_id, (None, None, None))
                item.update(ats_application_id=row.ats_application_id, report_id=rid,
                            final_score=score, recommendation=decision)
            items.append(item)
        return {"items": items, "total": total}

    @router.get("/api/studio/sessions/{session_id}")
    def session_detail(session_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
        return service.session_view(db, service.access_session(db, str(session_id), user), user)

    @router.get("/api/studio/reports")
    def reports(user: User = Depends(recruiter), db: Session = Depends(get_db),
                limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0)):
        query = select(InterviewReport).join(StudioSession, InterviewReport.session_id == StudioSession.session_id)
        if user.role == "recruiter":
            query = query.where(StudioSession.recruiter_id == user.user_id)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        fields = ("candidate", "role", "recommendation", "generated_at", "mode", "model")
        snapshot = InterviewReport.snapshot
        summaries = query.with_only_columns(InterviewReport.report_id, InterviewReport.session_id,
            InterviewReport.candidate_id, snapshot["final_score"].as_float().label("final_score"),
            snapshot["questions_answered"].as_integer().label("questions_answered"),
            snapshot["total_questions"].as_integer().label("total_questions"),
            *(snapshot[field].as_string().label(field) for field in fields))
        rows = db.execute(summaries.order_by(InterviewReport.created_at.desc(), InterviewReport.report_id)
                          .offset(offset).limit(limit)).mappings()
        # Older snapshots predate the evaluator label. Use the saved model for every summary.
        items = [dict(row, evaluation_mode=evaluation_mode(row["mode"], row["model"])) for row in rows]
        return {"items": items, "total": total}

    def authorized_report(report_id: UUID, user: User, db: Session) -> InterviewReport:
        report = db.get(InterviewReport, str(report_id))
        if not report:
            raise HTTPException(404, "Report not found.")
        service.access_session(db, report.session_id, user, recruiter_only=True)
        return report

    @router.get("/api/studio/reports/{report_id}")
    def report_detail(report_id: UUID, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        return authorized_report(report_id, user, db).snapshot

    @router.get("/api/studio/reports/{report_id}/json")
    def report_json(report_id: UUID, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        snapshot = authorized_report(report_id, user, db).snapshot
        return Response(json.dumps(snapshot, ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="interview-{report_id}.json"'})

    @router.get("/api/studio/reports/{report_id}/pdf")
    def report_pdf(report_id: UUID, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        snapshot = authorized_report(report_id, user, db).snapshot
        return Response(render_pdf(snapshot), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="interview-{report_id}.pdf"'})

    def review_view(review: ReportReview | None):
        if review is None:
            return None
        reviewed_at = review.reviewed_at
        if reviewed_at.tzinfo is None:  # SQLite stores UTC without a timezone offset.
            reviewed_at = reviewed_at.replace(tzinfo=timezone.utc)
        return {"review_id": review.review_id, "report_id": review.report_id, "decision": review.decision,
                "note": review.note, "reviewer_id": review.reviewer_id, "reviewer_name": review.reviewer_name,
                "reviewed_at": reviewed_at.astimezone(timezone.utc)}

    @router.get("/api/studio/reports/{report_id}/review")
    def latest_review(report_id: UUID, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        authorized_report(report_id, user, db)
        review = db.scalar(select(ReportReview).where(ReportReview.report_id == str(report_id))
                           .order_by(ReportReview.reviewed_at.desc(), ReportReview.review_id.desc()).limit(1))
        return review_view(review)

    @router.post("/api/studio/reports/{report_id}/review")
    def save_review(report_id: UUID, data: HumanReviewRequest, user: User = Depends(recruiter), db: Session = Depends(get_db)):
        report = authorized_report(report_id, user, db)
        previous = db.scalar(select(ReportReview).where(ReportReview.report_id == str(report_id))
                             .order_by(ReportReview.reviewed_at.desc(), ReportReview.review_id.desc()).limit(1))
        if previous and previous.reviewer_id == user.user_id and previous.decision == data.decision and previous.note == data.note:
            return review_view(previous)
        review = ReportReview(report_id=report.report_id, reviewer_id=user.user_id, reviewer_name=user.full_name,
                              decision=data.decision, note=data.note)
        db.add(review)
        service.audit(db, db.get(StudioSession, report.session_id), "human_review_recorded",
                      decision=data.decision, reviewer_id=user.user_id)
        db.commit()
        return review_view(review)

    return router
