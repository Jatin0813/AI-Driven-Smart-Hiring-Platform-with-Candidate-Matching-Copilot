"""M3 persistence, separate from the earlier practice-interview tables."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models import json_type


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid4())


class StudioSession(Base):
    __tablename__ = "studio_sessions"
    __table_args__ = (CheckConstraint("status IN ('not_started','in_progress','evaluating','completed','failed')", name="ck_studio_session_status"),)
    session_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("candidates.candidate_id", ondelete="SET NULL"), index=True, nullable=True)
    candidate_name: Mapped[str] = mapped_column(String(200))
    recruiter_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True)
    ats_application_id: Mapped[int | None] = mapped_column(ForeignKey("ats_applications.application_id", ondelete="SET NULL"), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(24), default="not_started", index=True)
    mode: Mapped[str] = mapped_column(String(12))
    model: Mapped[str] = mapped_column(String(120))
    rubric_version: Mapped[str] = mapped_column(String(80))
    selection_threshold: Mapped[float] = mapped_column(Float)
    total_questions: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudioQuestion(Base):
    __tablename__ = "studio_questions"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_studio_question_position"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 10)", name="ck_studio_question_score"),
        CheckConstraint("status IN ('pending','evaluating','evaluated','failed')", name="ck_studio_question_status"),
    )
    question_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("studio_sessions.session_id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[list] = mapped_column(json_type, default=list)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rubric_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evaluation_id: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InterviewReport(Base):
    __tablename__ = "studio_reports"
    report_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("studio_sessions.session_id", ondelete="RESTRICT"), unique=True, index=True)
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("candidates.candidate_id", ondelete="SET NULL"), nullable=True, index=True)
    snapshot: Mapped[dict] = mapped_column(json_type)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)

    @property
    def final_score(self) -> float:
        return self.snapshot["final_score"]

    @property
    def recommendation(self) -> str:
        return self.snapshot["recommendation"]


@event.listens_for(InterviewReport, "before_update")
def immutable_report(mapper, connection, target):
    from sqlalchemy import inspect
    if inspect(target).attrs.snapshot.history.has_changes():
        raise ValueError("Completed report snapshots are immutable; create a new interview for re-evaluation.")


class InterviewLog(Base):
    __tablename__ = "interview_logs"
    log_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("candidates.candidate_id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("studio_sessions.session_id", ondelete="CASCADE"), index=True)
    question_id: Mapped[str | None] = mapped_column(ForeignKey("studio_questions.question_id", ondelete="SET NULL"), nullable=True, index=True)
    evaluation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event: Mapped[str] = mapped_column(String(60))
    details: Mapped[dict] = mapped_column(json_type, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ReportReview(Base):
    """Append-only human judgement, deliberately separate from the AI snapshot."""
    __tablename__ = "studio_report_reviews"
    __table_args__ = (CheckConstraint("decision IN ('advance','hold','decline')", name="ck_studio_review_decision"),)
    review_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("studio_reports.report_id", ondelete="RESTRICT"), index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    reviewer_name: Mapped[str] = mapped_column(String(200))
    decision: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
