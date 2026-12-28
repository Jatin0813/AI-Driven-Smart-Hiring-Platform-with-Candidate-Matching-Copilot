"""Validated model output and separate candidate/recruiter API contracts."""
import math
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float = Field(ge=0, le=10, allow_inf_nan=False)
    feedback: str = Field(min_length=10, max_length=10000)
    evidence: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("score", mode="before")
    @classmethod
    def finite_number(cls, value: Any):
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
            raise ValueError("Score must be a finite number from 0 through 10.")
        return value

    @field_validator("feedback")
    @classmethod
    def useful_feedback(cls, value: str):
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Feedback must describe the answer evidence.")
        return value

    @field_validator("evidence")
    @classmethod
    def useful_evidence(cls, values: list[str]):
        if any(not v.strip() or len(v) > 2000 for v in values):
            raise ValueError("Evidence must contain nonempty concise statements.")
        return [v.strip() for v in values]


class StartInterview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: int = Field(gt=0)
    role: str = Field(min_length=2, max_length=240)
    ats_application_id: int | None = Field(default=None, gt=0)

    @field_validator("role")
    @classmethod
    def role_not_blank(cls, value):
        if len(value.strip()) < 2:
            raise ValueError("Enter the job role.")
        return value.strip()


class SubmitAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID
    question_id: UUID
    answer: str = Field(min_length=1, max_length=30000)

    @field_validator("answer")
    @classmethod
    def answer_not_blank(cls, value):
        if not value.strip():
            raise ValueError("Write an answer before continuing.")
        return value.strip()


class FinalReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID


class CandidateAcknowledgement(BaseModel):
    session_id: str
    question_id: str
    status: str
    answered_questions: int
    total_questions: int
    completed: bool
    retry_allowed: bool
    message: str


class RecruiterAcknowledgement(CandidateAcknowledgement):
    score: float | None = None
    feedback: str | None = None
    report_id: str | None = None


class HumanReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["advance", "hold", "decline"]
    note: str = Field(min_length=5, max_length=5000)

    @field_validator("note")
    @classmethod
    def meaningful_note(cls, value):
        if len(value.strip()) < 5:
            raise ValueError("Explain the review decision in at least five characters.")
        return value.strip()
