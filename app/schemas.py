"""Validated API request and response payloads."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EducationEntry(BaseModel):
    degree: str = ""
    institution: str = ""
    year: str = ""


class CandidateProfile(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    education: str = ""
    experience: str = ""
    experience_years: int | None = Field(default=None, ge=0, le=60)
    education_details: list[EducationEntry] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    extraction_report: dict = Field(default_factory=dict)


class CandidateOut(CandidateProfile):
    model_config = ConfigDict(from_attributes=True)
    candidate_id: int
    created_at: datetime | None = None
    resume_filename: str = ""
    review_status: str = "pending_review"
    review_notes: str = ""
    reviewed_at: datetime | None = None
    account_deletion_available: bool = False


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=10, max_length=128)
    role: str = Field(pattern="^(candidate|recruiter|hr_manager)$")
    organization: str = Field(default="", max_length=200)
    invite_code: str = Field(default="", max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=1, max_length=128)
    expected_role: str | None = Field(default=None, pattern="^(candidate|recruiter|hr_manager)$")


class EmailTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class JobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    description: str = Field(min_length=40, max_length=30000)
    required_skills: list[str] = Field(default_factory=list, max_length=50)
    preferred_skills: list[str] = Field(default_factory=list, max_length=50)
    education_requirement: str = Field(default="", max_length=80)
    min_experience: int | None = Field(default=None, ge=0, le=60)


class MatchRequest(BaseModel):
    job_id: int
    candidate_id: int | None = None


class AtsSyncRequest(BaseModel):
    job_id: int
    candidate_id: int
    external_consent: bool = False


class ApplicationCreate(BaseModel):
    job_id: int
    source: str = Field(default="Company portal", pattern="^(Company portal|LinkedIn|Naukri|Referral|Other)$")
    candidate_id: int | None = Field(default=None, gt=0)
    cover_letter: str = Field(default="", max_length=8000)


class ApplicationStatusUpdate(BaseModel):
    status: str = Field(pattern="^(screened|interview|offered|hired|rejected|withdrawn)$")
    reviewer_notes: str = Field(default="", max_length=4000)


class PipelineStageUpdate(BaseModel):
    stage: str = Field(pattern="^(matched|screened|interview|offered|hired|declined)$")


class InterviewQuestionsRequest(BaseModel):
    job_id: int | None = None
    candidate_id: int | None = None
    count: int = Field(default=5, ge=1, le=10)
    question_type: str = Field(default="written", pattern="^(written|mcq)$")
    use_external_llm: bool = False
    external_data_consent: bool = False


class InterviewAnswerRequest(BaseModel):
    question_id: int
    answer: str = Field(min_length=1, max_length=15000)
    session_id: int | None = None


class ApprovalReview(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    notes: str = Field(default="", max_length=4000)


class ScreeningReview(BaseModel):
    score: int = Field(ge=1, le=5)
    feedback: str = Field(default="", max_length=4000)


class CandidateReview(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|needs_changes)$")
    notes: str = Field(default="", max_length=4000)
