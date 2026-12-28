"""Recruitment Copilot API: role-based accounts and milestone 1–4 workflows."""

from contextlib import asynccontextmanager

import csv
import hashlib
import hmac
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, func, inspect, or_, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base, engine, get_db
from app.models import (
    Application, Approval, AtsSyncEvent, AuthSession, Candidate, CandidateMatch,
    EmailToken, InterviewQuestion, InterviewResult, InterviewSession, Job,
    SkillGapReport, User, VoiceScreening,
)
from app.schemas import (
    ApplicationCreate, ApplicationStatusUpdate, ApprovalReview, AtsSyncRequest,
    CandidateOut, CandidateProfile, CandidateReview, EmailTokenRequest,
    InterviewAnswerRequest, InterviewQuestionsRequest, JobCreate, LoginRequest,
    MatchRequest, PasswordResetConfirm, PasswordResetRequest, PipelineStageUpdate,
    RegisterRequest, ScreeningReview,
)
from app.services.matching import compare_candidate, normalize_skills, suggest_questions
from app.services.learning import build_learning_plan
from app.services.practice_mcq import PREFIX as MCQ_PREFIX, grade_choice, suggest_mcqs
from app.services.email_service import send_email
from app.services.extraction_report import build_extraction_report
from app.services.integrations import (
    IntegrationError, generate_interview_questions, integration_status,
    sync_ats_webhook, transcribe_audio,
)
from app.services.resume_parser import extract_resume_text, parse_candidate_profile
from app.services.security import digest_token, hash_password, new_session_token, verify_password
from app.services.extraction.skill_extractor import extract_skills
from db.models import ExportJob, ATSApplication, ATSCandidate
from interview.config import settings as studio_settings
from app.core.http_guards import HTTPGuards
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app):
    create_tables()
    yield


app = FastAPI(title="Recruitment Copilot API", version="3.0.0", lifespan=lifespan)
app.add_middleware(HTTPGuards, max_bytes=(settings.max_upload_mb + 1) * 1024 * 1024)
app.add_middleware(CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip() and x.strip() != "*"],
    allow_credentials=False, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"], expose_headers=["X-Request-ID"])
bearer = HTTPBearer(auto_error=False)
MAX_BYTES = settings.max_upload_mb * 1024 * 1024
ALLOWED_RESUMES = {".pdf", ".docx"}
ROLE_NAMES = {"candidate": "Candidate", "recruiter": "Institute / company", "hr_manager": "Evaluator / moderator"}


def create_tables() -> None:
    """Create missing local tables and add safe nullable columns to old SQLite demos."""
    if settings.app_env.casefold() == "production" and settings.email_mode.casefold() != "smtp":
        raise RuntimeError("Production mode requires SMTP email delivery for account recovery.")
    if settings.app_env.casefold() == "production" and not settings.smtp_host:
        raise RuntimeError("Production mode requires SMTP_HOST for account recovery.")
    if settings.require_email_verification and settings.email_mode.casefold() != "smtp" and not _demo_codes_enabled():
        raise RuntimeError("Email verification requires SMTP or explicitly enabled local demo codes.")
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            tables = set(inspect(connection).get_table_names())
            for table, name, definition in (
                ("jobs", "education_requirement", "VARCHAR(80) NOT NULL DEFAULT ''"),
                ("applications", "source", "VARCHAR(40) NOT NULL DEFAULT 'Unknown'"),
            ):
                if table in tables and name not in {c["name"] for c in inspect(connection).get_columns(table)}:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
            if "users" in tables:
                user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
                if "email_verified" not in user_columns:
                    connection.execute(text("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1"))
            if "candidates" in tables:
                columns = {column["name"] for column in inspect(connection).get_columns("candidates")}
                additions = {
                    "skills": "TEXT NOT NULL DEFAULT ''",
                    "experience_years": "INTEGER",
                    "owner_user_id": "INTEGER REFERENCES users(user_id) ON DELETE SET NULL",
                    "review_status": "TEXT NOT NULL DEFAULT 'pending_review'",
                    "reviewed_by": "INTEGER REFERENCES users(user_id) ON DELETE SET NULL",
                    "review_notes": "TEXT NOT NULL DEFAULT ''",
                    "reviewed_at": "DATETIME",
                }
                for name, definition in additions.items():
                    if name not in columns:
                        connection.execute(text(f"ALTER TABLE candidates ADD COLUMN {name} {definition}"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_candidates_owner_user_id ON candidates(owner_user_id)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_candidates_review_status ON candidates(review_status)"))
            if "candidate_matches" in tables:
                match_columns = {column["name"] for column in inspect(connection).get_columns("candidate_matches")}
                if "stage" not in match_columns:
                    connection.execute(text("ALTER TABLE candidate_matches ADD COLUMN stage TEXT NOT NULL DEFAULT 'matched'"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_candidate_matches_stage ON candidate_matches(stage)"))


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _check_demo_account(user: User) -> None:
    if (studio_settings.mode == "live" or settings.app_env.casefold() == "production") and (
        user.email.casefold() in {"demo.recruiter@example.test", "demo.candidate@example.test"}
    ):
        raise HTTPException(403, "The fictional demonstration accounts are disabled in this environment.")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    """Resolve an active account from its opaque, revocable bearer session."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    digest = digest_token(credentials.credentials)
    session = db.get(AuthSession, digest)
    if not session or session.revoked or _as_utc(session.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="This account is unavailable.", headers={"WWW-Authenticate": "Bearer"})
    _check_demo_account(user)
    if settings.require_email_verification and not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email to use this account.")
    db.info["auth_token_digest"] = digest
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Your account role cannot use this action.")
        return user
    return dependency


def _public_user(user: User) -> dict:
    return {
        "studio_mode": studio_settings.mode,
        "studio_evaluation_mode": studio_settings.evaluation_mode,
        "user_id": user.user_id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "role_label": ROLE_NAMES.get(user.role, user.role),
        "organization": user.organization,
        "email_verified": user.email_verified,
    }


def _issue_session(user: User, db: Session) -> dict:
    _check_demo_account(user)
    token = new_session_token()
    expires = datetime.now(timezone.utc) + timedelta(hours=settings.session_hours)
    db.add(AuthSession(token_digest=digest_token(token), user_id=user.user_id, expires_at=expires))
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": expires.isoformat(), "user": _public_user(user)}


def _new_email_token(user: User, purpose: str, db: Session) -> str:
    token = new_session_token()
    lifetime = timedelta(hours=2) if purpose == "verify_email" else timedelta(minutes=45)
    now = datetime.now(timezone.utc)
    previous = db.scalars(select(EmailToken).where(
        EmailToken.user_id == user.user_id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None),
    )).all()
    for item in previous:
        item.used_at = now
    db.add(EmailToken(token_digest=digest_token(token), user_id=user.user_id, purpose=purpose, expires_at=now + lifetime))
    db.commit()
    return token


def _demo_codes_enabled() -> bool:
    return (settings.show_demo_email_codes and settings.app_env.casefold() == "development"
            and settings.email_mode.casefold() != "smtp")


def _development_token_response(token: str | None) -> dict:
    if _demo_codes_enabled():
        return {"development_token": token} if token else {}
    return {}


def _candidate_out(record: Candidate) -> CandidateOut:
    fallback = {
        "name": record.name, "email": record.email, "phone": record.phone,
        "education": record.education, "experience": record.experience,
        "experience_years": record.experience_years,
        "skills": [part.strip() for part in (record.skills or "").split(",") if part.strip()],
    }
    profile = CandidateProfile.model_validate(record.profile_json or fallback)
    return CandidateOut(**profile.model_dump(), candidate_id=record.candidate_id,
                        created_at=record.created_at,
                        resume_filename=Path(record.resume_path).suffix.upper().lstrip("."),
                        review_status=record.review_status, review_notes=record.review_notes,
                        reviewed_at=record.reviewed_at,
                        account_deletion_available=record.owner_user_id is not None)


def applicant_ids(user: User, job_id: int | None = None):
    query = select(Application.candidate_id).join(Job).where(Job.owner_user_id == user.user_id)
    return query.where(Application.job_id == job_id) if job_id is not None else query


def check_recruiter_profile(user: User, candidate_id: int, db: Session, job_id: int | None = None):
    if user.role == "recruiter" and db.scalar(applicant_ids(user, job_id).where(Application.candidate_id == candidate_id).limit(1)) is None:
        raise HTTPException(403, "This profile has no application in the selected scope.")


def _job_access(user: User, job: Job) -> bool:
    return user.role == "hr_manager" or job.owner_user_id == user.user_id


def _get_candidate(candidate_id: int, db: Session) -> Candidate:
    candidate = db.get(Candidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    return candidate


def _get_job(job_id: int, db: Session) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


def _create_job(data: JobCreate, owner: User, db: Session) -> Job:
    minimum_years = data.min_experience
    if minimum_years is None:
        experience = re.search(r"(?:experience\s*:\s*|minimum(?: of)?\s+|at least\s+)(\d{1,2})\+?\s*years?\b|\b(\d{1,2})\+?\s*years?\s+(?:of\s+)?experience\b", data.description, re.I)
        if experience:
            parsed = int(experience.group(1) or experience.group(2))
            minimum_years = parsed if parsed <= 60 else None
    derived = extract_skills(data.description)
    required = normalize_skills(data.required_skills or derived)
    job = Job(
        owner_user_id=owner.user_id, title=data.title.strip(), company=data.company.strip() or owner.organization,
        location=data.location.strip(), description=data.description.strip(), required_skills=required,
        preferred_skills=normalize_skills(data.preferred_skills), min_experience=minimum_years,
        education_requirement=data.education_requirement.strip(),
        status="pending_review",
    )
    db.add(job)
    db.flush()
    db.add(Approval(entity_type="job", entity_id=job.job_id, requested_by=owner.user_id, decision="pending"))
    db.commit()
    db.refresh(job)
    return job


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    """Create an account; moderator accounts require an administrator-provided invite."""
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if data.role == "hr_manager":
        invite = settings.moderator_invite_code
        if not invite or not hmac.compare_digest(data.invite_code, invite):
            raise HTTPException(status_code=403, detail="A valid evaluator invite code is required. Set MODERATOR_INVITE_CODE in the backend .env file.")
    user = User(
        full_name=data.full_name.strip(), email=email, password_hash=hash_password(data.password),
        role=data.role, organization=data.organization.strip(),
        email_verified=not settings.require_email_verification,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    if settings.require_email_verification:
        token = _new_email_token(user, "verify_email", db)
        try:
            delivered = send_email(email, "Verify your Recruitment Copilot account", f"Your verification code is: {token}\n\nEnter this code in the Verify email section of the app.")
        except Exception as exc:
            raise HTTPException(status_code=503, detail="The verification email could not be sent. Check the SMTP configuration.") from exc
        return {"message": "Account created. Verify your email before signing in.", **_development_token_response(token if not delivered else None)}
    return _issue_session(user, db)


@app.post("/api/auth/login")
def login(data: LoginRequest, db: Session = Depends(get_db)) -> dict:
    email = data.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if not user or not user.active or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    _check_demo_account(user)
    if data.expected_role and user.role != data.expected_role:
        raise HTTPException(status_code=403, detail=f"This account belongs to the {ROLE_NAMES.get(user.role, user.role)} workspace.")
    if settings.require_email_verification and not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email before signing in.")
    return _issue_session(user, db)


@app.post("/api/auth/verify-email")
def verify_email(data: EmailTokenRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    token_record = db.get(EmailToken, digest_token(data.token))
    if not token_record or token_record.purpose != "verify_email" or token_record.used_at:
        raise HTTPException(status_code=400, detail="This verification code is invalid or already used.")
    if _as_utc(token_record.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This verification code has expired. Request a new one.")
    user = db.get(User, token_record.user_id)
    if not user:
        raise HTTPException(status_code=400, detail="This verification code is no longer valid.")
    user.email_verified = True
    token_record.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "verified", "message": "Email verified. You can now sign in."}


@app.post("/api/auth/verification/request")
def request_verification(data: PasswordResetRequest, db: Session = Depends(get_db)) -> dict:
    email = data.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    token = _new_email_token(user, "verify_email", db) if user and not user.email_verified else None
    delivered = False
    if token and settings.email_mode.casefold() == "smtp":
        try:
            delivered = send_email(email, "Verify your Recruitment Copilot account", f"Your verification code is: {token}\n\nEnter this code in the Verify email section of the app.")
        except Exception:
            delivered = False
    response = {"message": "If that account needs verification, instructions have been sent."}
    response.update(_development_token_response(token if not delivered else None))
    return response


@app.post("/api/auth/password-reset/request")
def request_password_reset(data: PasswordResetRequest, db: Session = Depends(get_db)) -> dict:
    if settings.email_mode.casefold() != "smtp" and not _demo_codes_enabled():
        raise HTTPException(503, "Password recovery is unavailable until the project owner configures email delivery.")
    email = data.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    token = _new_email_token(user, "password_reset", db) if user else new_session_token()
    delivered = False
    if user and settings.email_mode.casefold() == "smtp":
        try:
            delivered = send_email(email, "Reset your Recruitment Copilot password", f"Your password reset code is: {token}\n\nEnter this code in the Forgot password section of the app. It expires in 45 minutes.")
        except Exception:
            delivered = False
    response = {"message": "If an account exists for that address, reset instructions have been sent."}
    response.update(_development_token_response(token if not delivered else None))
    return response


@app.post("/api/auth/password-reset/confirm")
def confirm_password_reset(data: PasswordResetConfirm, db: Session = Depends(get_db)) -> dict[str, str]:
    token_record = db.get(EmailToken, digest_token(data.token))
    if not token_record or token_record.purpose != "password_reset" or token_record.used_at:
        raise HTTPException(status_code=400, detail="This reset code is invalid or already used.")
    if _as_utc(token_record.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset code has expired. Request a new one.")
    user = db.get(User, token_record.user_id)
    if not user or not user.active:
        raise HTTPException(status_code=400, detail="This reset code is no longer valid.")
    user.password_hash = hash_password(data.new_password)
    token_record.used_at = datetime.now(timezone.utc)
    db.execute(update(AuthSession).where(AuthSession.user_id == user.user_id).values(revoked=True))
    db.commit()
    return {"status": "password_reset", "message": "Password changed. Sign in with your new password."}


@app.get("/api/auth/me")
def who_am_i(user: User = Depends(current_user)) -> dict:
    return _public_user(user)


@app.post("/api/auth/logout")
def logout(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    digest = db.info.get("auth_token_digest")
    session = db.get(AuthSession, digest) if digest else None
    if session:
        session.revoked = True
        db.commit()
    return {"status": "signed_out"}


@app.post("/api/upload_resume", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(require_roles("candidate")),
    db: Session = Depends(get_db),
) -> CandidateOut:
    """Parse and save a candidate's PDF/DOCX resume, linked to the signed-in account."""
    filename = Path(file.filename or "resume").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_RESUMES:
        raise HTTPException(status_code=415, detail="Upload a PDF or DOCX file.")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_mb} MB limit.")
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    try:
        document_text = extract_resume_text(data, filename)
        profile = parse_candidate_profile(document_text)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="This file could not be read. Try another PDF or DOCX.") from exc
    if not document_text.strip():
        raise HTTPException(status_code=422, detail="No readable text found. Scanned image-only PDFs are not supported yet.")
    profile.email = profile.email or user.email
    profile.extraction_report = build_extraction_report(profile, document_text)
    upload_dir = Path(settings.upload_dir) / "resumes"
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / f"{uuid4().hex}{suffix}"
    stored_path.write_bytes(data)
    candidate = Candidate(
        owner_user_id=user.user_id, name=profile.name, email=profile.email or user.email, phone=profile.phone,
        skills=", ".join(profile.skills), education=profile.education, experience=profile.experience,
        experience_years=profile.experience_years, resume_path=str(stored_path), profile_json=profile.model_dump(),
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return CandidateOut(**profile.model_dump(), candidate_id=candidate.candidate_id,
                        created_at=candidate.created_at, resume_filename=filename)


@app.get("/api/candidates", response_model=list[CandidateOut])
def list_candidates(
    limit: int = 100,
    job_id: int | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[CandidateOut]:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500.")
    query = select(Candidate)
    if user.role == "candidate":
        query = query.where(Candidate.owner_user_id == user.user_id)
    if user.role == "recruiter":
        query = query.where(Candidate.candidate_id.in_(applicant_ids(user, job_id)))
    records = db.scalars(query.order_by(Candidate.created_at.desc()).limit(limit)).all()
    return [_candidate_out(record) for record in records]


@app.put("/api/candidates/{candidate_id}", response_model=CandidateOut)
def update_candidate_profile(
    candidate_id: int,
    profile: CandidateProfile,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> CandidateOut:
    candidate = _get_candidate(candidate_id, db)
    if user.role != "hr_manager" and candidate.owner_user_id != user.user_id:
        raise HTTPException(status_code=403, detail="You can only edit your own candidate profile.")
    candidate.name, candidate.email, candidate.phone = profile.name, profile.email, profile.phone
    candidate.skills = ", ".join(profile.skills)
    candidate.education, candidate.experience = profile.education, profile.experience
    candidate.experience_years, candidate.profile_json = profile.experience_years, profile.model_dump()
    candidate.review_status, candidate.reviewed_by, candidate.reviewed_at = "pending_review", None, None
    candidate.review_notes = ""
    db.commit()
    db.refresh(candidate)
    return _candidate_out(candidate)


def _managed_upload_path(stored_path: str) -> Path | None:
    """Return a stored file path only when it resolves inside the configured upload folder."""
    if not stored_path:
        return None
    resolved = Path(stored_path).resolve()
    upload_root = Path(settings.upload_dir).resolve()
    if resolved == upload_root or upload_root not in resolved.parents:
        return None
    return resolved


@app.delete("/api/candidates/{candidate_id}")
def delete_candidate_data(
    candidate_id: int,
    delete_account: bool = False,
    user: User = Depends(require_roles("hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently remove a candidate profile or all profiles and account-owned data."""
    selected = _get_candidate(candidate_id, db)
    owner_id = selected.owner_user_id
    if delete_account and owner_id is None:
        raise HTTPException(status_code=409, detail="This legacy profile is not linked to a candidate login account; delete the profile only.")
    if delete_account:
        candidate_account = db.get(User, owner_id)
        if not candidate_account or candidate_account.role != "candidate":
            raise HTTPException(status_code=409, detail="The linked login is not a candidate account, so it cannot be deleted from this page.")
    candidate_query = select(Candidate)
    if delete_account:
        candidate_query = candidate_query.where(Candidate.owner_user_id == owner_id)
    else:
        candidate_query = candidate_query.where(Candidate.candidate_id == candidate_id)
    candidates = db.scalars(candidate_query).all()
    candidate_ids = [record.candidate_id for record in candidates]
    owner_ids = [owner_id] if delete_account and owner_id is not None else []

    # Retain finalized evidence for recruiters. A removed profile cannot authorize a later ATS write.
    targets = select(ATSApplication.application_id).join(ATSCandidate).where(
        ATSCandidate.candidate_id.in_(candidate_ids))
    linked = ExportJob.application_id.in_(targets)
    db.execute(update(ExportJob).where(linked, ExportJob.state.in_(
        ["pending", "awaiting_approval", "failed", "uncertain"])).values(
            state="blocked", last_error="Profile removed. This export cannot be sent."))
    if db.scalar(select(ExportJob.id).where(linked, ExportJob.state == "in_progress").limit(1)):
        raise HTTPException(409, "An ATS update is in progress. Wait for delivery to finish and try again.")

    question_query = select(InterviewQuestion.question_id).where(InterviewQuestion.candidate_id.in_(candidate_ids))
    session_query = select(InterviewSession.session_id).where(InterviewSession.candidate_id.in_(candidate_ids))
    screening_query = select(VoiceScreening)
    if owner_ids:
        question_query = select(InterviewQuestion.question_id).where(
            or_(InterviewQuestion.candidate_id.in_(candidate_ids), InterviewQuestion.created_by.in_(owner_ids))
        )
        session_query = select(InterviewSession.session_id).where(
            or_(InterviewSession.candidate_id.in_(candidate_ids), InterviewSession.user_id.in_(owner_ids))
        )
        screening_query = screening_query.where(
            or_(VoiceScreening.candidate_id.in_(candidate_ids), VoiceScreening.owner_user_id.in_(owner_ids))
        )
    else:
        screening_query = screening_query.where(VoiceScreening.candidate_id.in_(candidate_ids))

    question_ids = list(db.scalars(question_query).all())
    session_ids = list(db.scalars(session_query).all())
    screenings = db.scalars(screening_query).all()
    stored_files = {record.resume_path for record in candidates if record.resume_path}
    stored_files.update(record.audio_path for record in screenings if record.audio_path)
    managed_files = {path for value in stored_files if (path := _managed_upload_path(value)) is not None}
    skipped_files = len(stored_files) - len(managed_files)

    deleted_counts: dict[str, int] = {}

    def remove_rows(label: str, statement) -> None:
        result = db.execute(statement)
        deleted_counts[label] = max(result.rowcount or 0, 0)

    result_rows = delete(InterviewResult)
    result_conditions = []
    if session_ids:
        result_conditions.append(InterviewResult.session_id.in_(session_ids))
    if question_ids:
        result_conditions.append(InterviewResult.question_id.in_(question_ids))
    if result_conditions:
        remove_rows("interview_answers", result_rows.where(or_(*result_conditions)))
    remove_rows("interview_sessions", delete(InterviewSession).where(InterviewSession.session_id.in_(session_ids)))
    remove_rows("interview_questions", delete(InterviewQuestion).where(InterviewQuestion.question_id.in_(question_ids)))
    remove_rows("voice_screenings", delete(VoiceScreening).where(VoiceScreening.screening_id.in_([row.screening_id for row in screenings])))
    remove_rows("applications", delete(Application).where(Application.candidate_id.in_(candidate_ids)))
    remove_rows("matches", delete(CandidateMatch).where(CandidateMatch.candidate_id.in_(candidate_ids)))
    remove_rows("skill_gap_reports", delete(SkillGapReport).where(SkillGapReport.candidate_id.in_(candidate_ids)))
    remove_rows("ats_events", delete(AtsSyncEvent).where(AtsSyncEvent.candidate_id.in_(candidate_ids)))
    remove_rows("candidate_approvals", delete(Approval).where(
        Approval.entity_type == "candidate", Approval.entity_id.in_(candidate_ids),
    ))
    remove_rows("candidate_profiles", delete(Candidate).where(Candidate.candidate_id.in_(candidate_ids)))

    if owner_ids:
        remove_rows("account_approvals", delete(Approval).where(Approval.requested_by.in_(owner_ids)))
        db.execute(update(Approval).where(Approval.reviewed_by.in_(owner_ids)).values(reviewed_by=None))
        remove_rows("email_tokens", delete(EmailToken).where(EmailToken.user_id.in_(owner_ids)))
        remove_rows("sessions", delete(AuthSession).where(AuthSession.user_id.in_(owner_ids)))
        account = db.get(User, owner_id)
        if account:
            db.delete(account)
            deleted_counts["candidate_accounts"] = 1
    db.commit()

    remaining_file_refs: set[Path] = set()
    if stored_files:
        remaining_candidate_paths = db.scalars(select(Candidate.resume_path).where(Candidate.resume_path.in_(stored_files))).all()
        remaining_audio_paths = db.scalars(select(VoiceScreening.audio_path).where(VoiceScreening.audio_path.in_(stored_files))).all()
        remaining_file_refs = {
            managed_path
            for value in (*remaining_candidate_paths, *remaining_audio_paths)
            if value and (managed_path := _managed_upload_path(value)) is not None
        }
    shared_files = managed_files & remaining_file_refs
    managed_files_to_remove = managed_files - shared_files

    files_removed = 0
    cleanup_failures = 0
    for stored_file in managed_files_to_remove:
        try:
            if stored_file.is_file():
                stored_file.unlink()
                files_removed += 1
        except OSError:
            cleanup_failures += 1

    return {
        "message": "Candidate data was deleted from this app.",
        "candidate_profiles_deleted": len(candidate_ids),
        "candidate_account_deleted": bool(owner_ids),
        "related_records_deleted": deleted_counts,
        "uploaded_files_removed": files_removed,
        "uploaded_files_needing_manual_cleanup": skipped_files + cleanup_failures,
        "uploaded_files_still_used_by_other_records": len(shared_files),
        "external_provider_copies_removed": False,
    }


@app.post("/api/candidates/{candidate_id}/review")
def review_candidate(
    candidate_id: int,
    review: CandidateReview,
    user: User = Depends(require_roles("hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    candidate = _get_candidate(candidate_id, db)
    candidate.review_status = review.decision
    candidate.reviewed_by = user.user_id
    candidate.review_notes = review.notes.strip()
    candidate.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"candidate_id": candidate.candidate_id, "review_status": candidate.review_status,
            "review_notes": candidate.review_notes, "reviewed_at": candidate.reviewed_at.isoformat()}


@app.post("/api/jobs", status_code=status.HTTP_201_CREATED)
def create_job(
    data: JobCreate,
    user: User = Depends(require_roles("recruiter")),
    db: Session = Depends(get_db),
) -> dict:
    job = _create_job(data, user, db)
    return _job_dict(job)


def _job_dict(job: Job) -> dict:
    return {
        "job_id": job.job_id, "title": job.title, "company": job.company, "location": job.location,
        "description": job.description, "required_skills": job.required_skills or [],
        "preferred_skills": job.preferred_skills or [], "min_experience": job.min_experience,
        "education_requirement": job.education_requirement,
        "status": job.status, "created_at": job.created_at.isoformat() if job.created_at else None,
    }


def _application_dict(application: Application, db: Session, candidate=None, job=None) -> dict:
    candidate = candidate or _get_candidate(application.candidate_id, db)
    job = job or _get_job(application.job_id, db)
    return {
        "application_id": application.application_id,
        "candidate_id": candidate.candidate_id,
        "candidate_name": candidate.name,
        "candidate_email": candidate.email,
        "job_id": job.job_id,
        "job_title": job.title,
        "company": job.company,
        "cover_letter": application.cover_letter,
        "source": application.source,
        "status": application.status,
        "reviewer_notes": application.reviewer_notes,
        "created_at": application.created_at.isoformat() if application.created_at else None,
        "updated_at": application.updated_at.isoformat() if application.updated_at else None,
    }


@app.post("/api/upload_jd", status_code=status.HTTP_201_CREATED)
async def upload_job_description(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=240),
    company: str = Form(default="", max_length=200),
    location: str = Form(default="", max_length=200),
    min_experience: int | None = Form(default=None, ge=0, le=60),
    education_requirement: str = Form(default="", max_length=80),
    user: User = Depends(require_roles("recruiter")),
    db: Session = Depends(get_db),
) -> dict:
    filename = Path(file.filename or "job_description").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt"}:
        raise HTTPException(status_code=415, detail="Upload a PDF, DOCX, or TXT job description.")
    data = await file.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(status_code=413 if data else 400, detail="The job description is empty or exceeds the upload limit.")
    try:
        description = data.decode("utf-8", errors="replace") if suffix == ".txt" else extract_resume_text(data, filename)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="The job description could not be read.") from exc
    if len(description.strip()) < 40:
        raise HTTPException(status_code=422, detail="Add a job description with at least 40 readable characters.")
    data_model = JobCreate(title=title, company=company, location=location, description=description,
                           min_experience=min_experience, education_requirement=education_requirement)
    return _job_dict(_create_job(data_model, user, db))


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: int, user: User = Depends(require_roles("hr_manager")),
               db: Session = Depends(get_db)) -> dict:
    try:
        job = db.scalar(select(Job).where(Job.job_id == job_id).with_for_update())
        if job is None:
            raise HTTPException(404, "Job not found.")
        title = job.title
        for model in (Application, CandidateMatch, SkillGapReport, AtsSyncEvent):
            db.execute(delete(model).where(model.job_id == job_id))
        for model in (InterviewQuestion, InterviewSession, VoiceScreening):
            db.execute(update(model).where(model.job_id == job_id).values(job_id=None))
        db.execute(delete(Approval).where(Approval.entity_type == "job", Approval.entity_id == job_id))
        db.delete(job)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A linked database record prevented deletion. The posting was kept.") from exc
    except OperationalError as exc:
        db.rollback()
        raise HTTPException(503, "The database could not finish deletion. Refresh the list and retry.") from exc
    return {"job_id": job_id, "message": f"{title} (#{job_id}) deleted."}


@app.get("/api/jobs")
def list_jobs(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    query = select(Job)
    if user.role == "candidate":
        query = query.where(Job.status == "active")
    elif user.role == "recruiter":
        query = query.where(Job.owner_user_id == user.user_id)
    jobs = db.scalars(query.order_by(Job.created_at.desc())).all()
    return [_job_dict(job) for job in jobs]


@app.post("/api/applications", status_code=status.HTTP_201_CREATED)
def apply_to_job(
    data: ApplicationCreate,
    user: User = Depends(require_roles("candidate")),
    db: Session = Depends(get_db),
) -> dict:
    owned = select(Candidate).where(Candidate.owner_user_id == user.user_id)
    if data.candidate_id is None:
        profiles = db.scalars(owned.limit(2)).all()
        if len(profiles) > 1:
            raise HTTPException(422, "Choose the candidate profile for this application.")
        candidate = next(iter(profiles), None)
    else:
        candidate = db.scalar(owned.where(Candidate.candidate_id == data.candidate_id))
        if candidate is None:
            raise HTTPException(404, "Candidate profile unavailable.")
    if not candidate:
        raise HTTPException(status_code=409, detail="Upload a resume and create your candidate profile before applying.")
    job = _get_job(data.job_id, db)
    if job.status != "active":
        raise HTTPException(status_code=409, detail="This job is not open for applications.")
    existing = db.scalar(select(Application).where(
        Application.candidate_id == candidate.candidate_id, Application.job_id == job.job_id,
    ))
    if existing:
        raise HTTPException(status_code=409, detail="You have already applied to this job.")
    application = Application(candidate_id=candidate.candidate_id, job_id=job.job_id,
                              source=data.source, cover_letter=data.cover_letter.strip())
    db.add(application)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "The job or application changed. Refresh your applications before trying again.") from exc
    db.refresh(application)
    return _application_dict(application, db)


@app.get("/api/applications")
def list_applications(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    query = (select(Application, Candidate, Job)
             .join(Candidate, Application.candidate_id == Candidate.candidate_id)
             .join(Job, Application.job_id == Job.job_id))
    if user.role == "candidate":
        query = query.where(Candidate.owner_user_id == user.user_id)
    elif user.role == "recruiter":
        query = query.where(Job.owner_user_id == user.user_id)
    applications = db.execute(query.order_by(Application.created_at.desc(), Application.application_id.desc()).limit(500))
    return [_application_dict(application, db, person, job) for application, person, job in applications]


@app.patch("/api/applications/{application_id}")
def update_application_status(
    application_id: int,
    data: ApplicationStatusUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    application = db.get(Application, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found.")
    if user.role == "candidate":
        candidate = _get_candidate(application.candidate_id, db)
        if candidate.owner_user_id != user.user_id:
            raise HTTPException(status_code=403, detail="You can only update your own application.")
        if data.status != "withdrawn" or application.status not in {"applied", "screened"}:
            raise HTTPException(status_code=403, detail="Candidates can withdraw applications that are still under review.")
    elif user.role == "recruiter":
        if not _job_access(user, _get_job(application.job_id, db)):
            raise HTTPException(status_code=403, detail="You can only manage applications to your own jobs.")
    elif user.role != "hr_manager":
        raise HTTPException(status_code=403, detail="Your account role cannot manage applications.")
    if application.status == "withdrawn":
        raise HTTPException(409, "The candidate has withdrawn this application.")
    if user.role != "candidate" and data.status == "withdrawn":
        raise HTTPException(status_code=422, detail="Only the candidate can withdraw an application.")
    application.status = data.status
    application.reviewer_notes = data.reviewer_notes.strip() if user.role != "candidate" else application.reviewer_notes
    application.reviewed_by = user.user_id if user.role != "candidate" else application.reviewed_by
    db.commit()
    db.refresh(application)
    return _application_dict(application, db)


@app.post("/api/match_candidates")
def match_candidates(
    data: MatchRequest,
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> list[dict]:
    job = _get_job(data.job_id, db)
    if not _job_access(user, job):
        raise HTTPException(status_code=403, detail="You can only run matches for your own job postings.")
    if job.status != "active":
        raise HTTPException(409, "Approve the job before running a match.")
    query = select(Candidate)
    if user.role == "recruiter":
        query = query.where(Candidate.candidate_id.in_(applicant_ids(user, job.job_id)))
    if data.candidate_id is not None:
        query = query.where(Candidate.candidate_id == data.candidate_id)
    candidates = db.scalars(query.order_by(Candidate.created_at.desc())).all()
    if data.candidate_id is not None and not candidates:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    results = []
    for candidate in candidates:
        try:
            comparison = compare_candidate(candidate, job)
        except (ImportError, OSError) as exc:
            raise HTTPException(503, "The local embedding model could not load. Check MATCH_EMBEDDING_MODEL and sentence-transformers.") from exc
        existing = db.scalar(select(CandidateMatch).where(
            CandidateMatch.candidate_id == candidate.candidate_id, CandidateMatch.job_id == job.job_id
        ))
        if existing:
            existing.score = comparison["score"]
            existing.matched_skills = comparison["matched_skills"]
            existing.missing_skills = comparison["missing_skills"]
            existing.explanation = comparison["explanation"]
            saved_stage = existing.stage
        else:
            existing = CandidateMatch(
                candidate_id=candidate.candidate_id, job_id=job.job_id, score=comparison["score"],
                matched_skills=comparison["matched_skills"], missing_skills=comparison["missing_skills"],
                explanation=comparison["explanation"],
            )
            db.add(existing)
            db.flush()
            saved_stage = existing.stage
        gap = db.scalar(select(SkillGapReport).where(
            SkillGapReport.candidate_id == candidate.candidate_id, SkillGapReport.job_id == job.job_id
        ))
        summary = "Required skills found in the profile: " + (", ".join(comparison["matched_skills"]) or "none identified")
        if gap:
            gap.missing_skills, gap.suggestions, gap.summary = comparison["missing_skills"], comparison["suggestions"], summary
        else:
            db.add(SkillGapReport(
                candidate_id=candidate.candidate_id, job_id=job.job_id,
                missing_skills=comparison["missing_skills"], suggestions=comparison["suggestions"], summary=summary,
            ))
        results.append({
            "match_id": existing.match_id, "candidate_id": candidate.candidate_id,
            "job_id": job.job_id, "candidate": _candidate_out(candidate).model_dump(mode="json"),
            "stage": saved_stage, **comparison,
        })
    db.commit()
    results.sort(key=lambda item: item["explanation"]["weighted_score"], reverse=True)
    return results


@app.get("/api/skill_gap")
def get_skill_gap(
    job_id: int,
    candidate_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    candidate, job = _get_candidate(candidate_id, db), _get_job(job_id, db)
    check_recruiter_profile(user, candidate_id, db, job_id)
    if not (user.role == "hr_manager" or (user.role == "recruiter" and _job_access(user, job)) or (user.role == "candidate" and candidate.owner_user_id == user.user_id)):
        raise HTTPException(status_code=403, detail="You cannot view this skill-gap report.")
    if user.role == "candidate" and job.status != "active":
        raise HTTPException(status_code=404, detail="That job is not open for candidate review.")
    # A saved match may predate the candidate's latest edits.
    return {"candidate_id": candidate_id, "job_id": job_id, **build_learning_plan(candidate, job)}


@app.get("/api/matches")
def list_matches(
    job_id: int | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    query = select(CandidateMatch)
    if user.role == "candidate":
        own_candidates = select(Candidate.candidate_id).where(Candidate.owner_user_id == user.user_id)
        query = query.where(CandidateMatch.candidate_id.in_(own_candidates))
        active_jobs = select(Job.job_id).where(Job.status == "active")
        query = query.where(CandidateMatch.job_id.in_(active_jobs))
    elif user.role == "recruiter":
        own_jobs = select(Job.job_id).where(Job.owner_user_id == user.user_id)
        query = query.where(CandidateMatch.job_id.in_(own_jobs), select(Application.application_id).where(
            Application.candidate_id == CandidateMatch.candidate_id, Application.job_id == CandidateMatch.job_id
        ).exists())
    if job_id is not None:
        query = query.where(CandidateMatch.job_id == job_id)
    rows = db.scalars(query.order_by(CandidateMatch.score.desc(), CandidateMatch.created_at.desc()).limit(500)).all()
    suggestions = {(gap.job_id, gap.candidate_id): gap.suggestions for gap in db.scalars(
        select(SkillGapReport).where(SkillGapReport.job_id.in_({row.job_id for row in rows}),
                                    SkillGapReport.candidate_id.in_({row.candidate_id for row in rows})))}
    return [{"suggestions": suggestions.get((row.job_id, row.candidate_id), []), "match_id": row.match_id, "candidate_id": row.candidate_id, "candidate_name": _get_candidate(row.candidate_id, db).name,
             "job_id": row.job_id, "job_title": _get_job(row.job_id, db).title, "score": row.score,
             "stage": row.stage,
             "matched_skills": row.matched_skills or [], "missing_skills": row.missing_skills or [],
             "explanation": row.explanation or {}, "human_review_required": True} for row in rows]


@app.patch("/api/matches/{match_id}/stage")
def update_match_stage(
    match_id: int,
    update: PipelineStageUpdate,
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    match = db.get(CandidateMatch, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Candidate match not found.")
    if user.role == "recruiter" and not _job_access(user, _get_job(match.job_id, db)):
        raise HTTPException(status_code=403, detail="You can only update the pipeline for your own job postings.")
    check_recruiter_profile(user, match.candidate_id, db, match.job_id)
    match.stage = update.stage
    db.commit()
    return {"match_id": match.match_id, "candidate_id": match.candidate_id, "job_id": match.job_id, "stage": match.stage}


@app.get("/api/integrations/status")
def integrations_status(user: User = Depends(current_user)) -> dict:
    return integration_status()


@app.post("/api/interview_questions", status_code=status.HTTP_201_CREATED)
def create_interview_questions(
    data: InterviewQuestionsRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    job = _get_job(data.job_id, db) if data.job_id else None
    candidate_id = data.candidate_id
    if user.role == "candidate":
        if candidate_id is not None:
            candidate = _get_candidate(candidate_id, db)
            if candidate.owner_user_id != user.user_id:
                raise HTTPException(403, "Choose a profile belonging to your account.")
        else:
            candidate = db.scalar(select(Candidate).where(Candidate.owner_user_id == user.user_id)
                                  .order_by(Candidate.created_at.desc(), Candidate.candidate_id.desc()))
        if candidate is None:
            raise HTTPException(409, "Upload a resume before creating interview practice questions.")
        candidate_id = candidate.candidate_id
    else:
        candidate = _get_candidate(candidate_id, db) if candidate_id is not None else None
        if candidate:
            check_recruiter_profile(user, candidate_id, db, data.job_id)
        if user.role == "recruiter" and job and not _job_access(user, job):
            raise HTTPException(status_code=403, detail="You can only use your own job postings.")
    if job and user.role == "candidate" and job.status != "active":
        raise HTTPException(status_code=404, detail="That job is not open for candidate practice.")
    source = "local_templates"
    if data.question_type == "mcq":
        if data.use_external_llm:
            raise HTTPException(400, "Multiple-choice practice uses the local question bank.")
        source = "local_mcq"
        suggestions = suggest_mcqs(job, candidate, data.count)
    elif data.use_external_llm:
        if not data.external_data_consent:
            raise HTTPException(status_code=400, detail="Confirm that you agree to send job criteria and skill names to the configured LLM provider.")
        if not integration_status()["llm_configured"]:
            raise HTTPException(status_code=503, detail="The optional LLM provider is not configured.")
        skill_names = normalize_skills((job.required_skills or []) if job else [])
        if not skill_names and candidate:
            skill_names = normalize_skills((candidate.profile_json or {}).get("skills", []))
        try:
            suggestions = generate_interview_questions(title=job.title if job else "General interview practice", skills=skill_names, count=data.count)
        except IntegrationError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        source = "configured_external_llm"
    else:
        suggestions = suggest_questions(job, candidate, data.count)
    saved = []
    for item in suggestions:
        if source != "local_mcq" and item["category"].startswith(MCQ_PREFIX):
            item["category"] = "Written"
        question = InterviewQuestion(job_id=job.job_id if job else None, candidate_id=candidate_id,
                                     category=item["category"], question=item["question"], created_by=user.user_id)
        db.add(question)
        db.flush()
        saved.append({"question_id": question.question_id, "source": source, **item,
                      "category": "Multiple choice" if source == "local_mcq" else question.category,
                      "question_type": data.question_type})
    db.commit()
    return saved


@app.post("/api/interview_simulation", status_code=status.HTTP_201_CREATED)
def save_interview_answer(
    data: InterviewAnswerRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    question = db.get(InterviewQuestion, data.question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Interview question not found.")
    if question.created_by != user.user_id:
        raise HTTPException(403, "This question belongs to another account.")
    candidate = _get_candidate(question.candidate_id, db) if question.candidate_id else None
    if user.role == "candidate" and candidate and candidate.owner_user_id != user.user_id:
        raise HTTPException(status_code=403, detail="This question is not attached to your profile.")
    if user.role == "candidate" and question.job_id:
        job = _get_job(question.job_id, db)
        if job.status != "active":
            raise HTTPException(status_code=403, detail="This interview practice is unavailable.")
    interview = db.get(InterviewSession, data.session_id) if data.session_id else None
    if data.session_id is not None and not interview:
        raise HTTPException(404, "Practice session not found.")
    if interview and interview.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="This interview session belongs to another account.")
    if interview and (interview.job_id != question.job_id or interview.candidate_id != question.candidate_id):
        raise HTTPException(409, "This question belongs to a different practice session.")
    answer = data.answer.strip()
    if not answer:
        raise HTTPException(422, "Enter an answer before saving.")
    try:
        feedback = grade_choice(question.category, answer)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if interview:
        previous_category = db.scalar(select(InterviewQuestion.category).join(InterviewResult)
                                      .where(InterviewResult.session_id == interview.session_id).limit(1))
        if previous_category and previous_category.startswith(MCQ_PREFIX) != bool(feedback):
            raise HTTPException(409, "Create a new practice set to change question types.")
    if feedback:
        # A retry after a lost acknowledgement should not inflate the score.
        previous = db.scalar(select(InterviewResult).where(InterviewResult.question_id == question.question_id))
        if previous:
            if previous.answer != answer or (interview and previous.session_id != interview.session_id):
                raise HTTPException(409, "This question has already been answered.")
            return {"session_id": previous.session_id, "result_id": previous.result_id,
                    "human_review_required": False, "message": "Answer already saved.", **feedback}
    if not interview:
        interview = InterviewSession(
            user_id=user.user_id, candidate_id=candidate.candidate_id if candidate else None,
            job_id=question.job_id, status="in_progress",
        )
        db.add(interview)
        db.flush()
    result = InterviewResult(session_id=interview.session_id, question_id=question.question_id, answer=answer)
    db.add(result)
    db.commit()
    db.refresh(result)
    if feedback:
        return {"session_id": interview.session_id, "result_id": result.result_id,
                "human_review_required": False, "message": "Answer checked and saved.", **feedback}
    return {
        "session_id": interview.session_id, "result_id": result.result_id,
        "message": "Answer saved. A human reviewer can add a score and feedback; this demo does not invent an automated interview score.",
        "human_review_required": True,
    }


@app.get("/api/interview/sessions")
def list_interview_sessions(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    query = select(InterviewSession)
    if user.role == "candidate":
        query = query.where(InterviewSession.user_id == user.user_id)
    elif user.role == "recruiter":
        own_jobs = select(Job.job_id).where(Job.owner_user_id == user.user_id)
        query = query.where(InterviewSession.job_id.in_(own_jobs), select(Application.application_id).where(
            Application.job_id == InterviewSession.job_id, Application.candidate_id == InterviewSession.candidate_id
        ).exists())
    sessions = db.scalars(query.order_by(InterviewSession.created_at.desc()).limit(100)).all()
    result = []
    for session in sessions:
        answers = db.execute(select(InterviewQuestion.category, InterviewResult.answer).join(InterviewResult)
                             .where(InterviewResult.session_id == session.session_id)).all()
        mcq = [grade_choice(category, answer) for category, answer in answers if category.startswith(MCQ_PREFIX)]
        result.append({"session_id": session.session_id, "candidate_id": session.candidate_id,
                       "job_id": session.job_id, "status": session.status,
                       "question_type": "mcq" if mcq else "written",
                       "correct_count": sum(bool(item.get("is_correct")) for item in mcq) if mcq else None,
                       "answer_count": len(answers), "created_at": session.created_at.isoformat() if session.created_at else None})
    return result


@app.get("/api/interview/sessions/{session_id}")
def get_interview_session(
    session_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    interview = db.get(InterviewSession, session_id)
    if not interview:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    if user.role == "candidate" and interview.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="This interview session belongs to another account.")
    if user.role == "recruiter" and (not interview.job_id or not _job_access(user, _get_job(interview.job_id, db))):
        raise HTTPException(status_code=403, detail="You cannot review this interview session.")
    check_recruiter_profile(user, interview.candidate_id, db, interview.job_id)
    answers = db.execute(select(InterviewResult, InterviewQuestion).join(InterviewQuestion)
                         .where(InterviewResult.session_id == interview.session_id)
                         .order_by(InterviewResult.result_id)).all()
    return {
        "session_id": interview.session_id, "candidate_id": interview.candidate_id,
        "job_id": interview.job_id, "status": interview.status,
        "answers": [{
            "result_id": result.result_id,
            "question_id": result.question_id,
            "question": question.question,
            **grade_choice(question.category, result.answer),
            "answer": result.answer,
            "reviewer_score": result.reviewer_score,
            "reviewer_feedback": result.reviewer_feedback,
        } for result, question in answers],
    }


@app.post("/api/interview/results/{result_id}/review")
def review_interview_result(
    result_id: int,
    review: ScreeningReview,
    user: User = Depends(require_roles("hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    result = db.get(InterviewResult, result_id)
    if not result:
        raise HTTPException(status_code=404, detail="Interview answer not found.")
    result.reviewer_score = review.score
    result.reviewer_feedback = review.feedback.strip()
    db.commit()
    return {"result_id": result.result_id, "reviewer_score": result.reviewer_score,
            "reviewer_feedback": result.reviewer_feedback}


@app.post("/api/ats/sync", status_code=status.HTTP_201_CREATED)
def sync_mock_ats(
    data: AtsSyncRequest,
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    candidate, job = _get_candidate(data.candidate_id, db), _get_job(data.job_id, db)
    if not _job_access(user, job):
        raise HTTPException(status_code=403, detail="You can only sync candidates for your own jobs.")
    check_recruiter_profile(user, candidate.candidate_id, db, job.job_id)
    if job.status != "active":
        raise HTTPException(status_code=409, detail="A moderator must approve this job before ATS sync.")
    if candidate.review_status != "approved":
        raise HTTPException(status_code=409, detail="A moderator must approve this candidate profile before ATS sync.")
    payload = {
        "candidate_id": candidate.candidate_id,
        "candidate_name": candidate.name,
        "candidate_email": candidate.email,
        "job_id": job.job_id,
        "job_title": job.title,
        "skills": (candidate.profile_json or {}).get("skills", []),
    }
    if data.external_consent:
        if not settings.ats_webhook_url:
            raise HTTPException(status_code=503, detail="No external ATS webhook is configured. The local mock remains available.")
        payload["external_data_consent"] = True
        try:
            provider_result = sync_ats_webhook(payload)
        except IntegrationError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        provider, event_status = "configured_webhook", "sent_to_external_ats"
        payload["provider_http_status"] = provider_result["http_status"]
    else:
        provider, event_status = "local_mock_ats", "synced_to_local_mock"
    event = AtsSyncEvent(candidate_id=candidate.candidate_id, job_id=job.job_id, provider=provider, status=event_status, payload=payload)
    db.add(event)
    db.commit()
    db.refresh(event)
    message = "Sent to the configured ATS webhook with your confirmation." if data.external_consent else "Saved to the local mock ATS adapter. No external ATS account was contacted."
    return {"event_id": event.event_id, "provider": event.provider, "status": event.status, "payload": payload, "message": message}


@app.get("/api/ats/events")
def ats_events(user: User = Depends(require_roles("recruiter", "hr_manager")), db: Session = Depends(get_db)) -> list[dict]:
    query = select(AtsSyncEvent)
    if user.role == "recruiter":
        owned_job_ids = select(Job.job_id).where(Job.owner_user_id == user.user_id)
        query = query.where(AtsSyncEvent.job_id.in_(owned_job_ids))
    events = db.scalars(query.order_by(AtsSyncEvent.created_at.desc()).limit(100)).all()
    return [{"event_id": e.event_id, "candidate_id": e.candidate_id, "job_id": e.job_id,
             "provider": e.provider, "status": e.status, "payload": e.payload,
             "created_at": e.created_at.isoformat() if e.created_at else None} for e in events]


@app.post("/api/screening", status_code=status.HTTP_201_CREATED)
async def create_voice_screening(
    candidate_id: int = Form(...),
    job_id: int | None = Form(default=None),
    transcript: str = Form(default="", max_length=20000),
    candidate_consent_to_transcribe: bool = Form(default=False),
    file: UploadFile | None = File(default=None),
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    candidate = _get_candidate(candidate_id, db)
    job = _get_job(job_id, db) if job_id else None
    if user.role == "recruiter" and job and not _job_access(user, job):
        raise HTTPException(status_code=403, detail="You can only screen candidates for your own jobs.")
    check_recruiter_profile(user, candidate_id, db, job_id)
    audio_path = ""
    audio_bytes = b""
    audio_filename = ""
    if file:
        suffix = Path(file.filename or "recording.wav").suffix.lower()
        if suffix not in {".wav", ".mp3", ".m4a", ".webm", ".ogg"}:
            raise HTTPException(status_code=415, detail="Upload a WAV, MP3, M4A, WEBM, or OGG audio file.")
        audio = await file.read(20 * 1024 * 1024 + 1)
        if len(audio) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Audio must be 20 MB or smaller.")
        audio_bytes = audio
        audio_filename = Path(file.filename or "recording.wav").name
        directory = Path(settings.upload_dir) / "screenings"
        directory.mkdir(parents=True, exist_ok=True)
        audio_path = str(directory / f"{uuid4().hex}{suffix}")
        Path(audio_path).write_bytes(audio)
    if not audio_path and not transcript.strip():
        raise HTTPException(status_code=400, detail="Provide an audio recording or a transcript for review.")
    transcript_text = transcript.strip()
    transcription_used = False
    transcription_warning = ""
    if audio_bytes and candidate_consent_to_transcribe and settings.transcription_url and not transcript_text:
        try:
            transcript_text = transcribe_audio(audio_bytes, audio_filename)
            transcription_used = True
        except IntegrationError as exc:
            transcription_warning = str(exc)
    screening = VoiceScreening(
        owner_user_id=user.user_id, candidate_id=candidate_id, job_id=job_id, audio_path=audio_path, transcript=transcript.strip(),
        status="pending_review", assessment={"automated_transcription": transcription_used, "human_review_required": True},
    )
    screening.transcript = transcript_text
    db.add(screening)
    db.commit()
    db.refresh(screening)
    return {"screening_id": screening.screening_id, "status": screening.status,
            "has_audio": bool(audio_path), "has_transcript": bool(transcript_text),
            "transcription_used": transcription_used,
            "message": transcription_warning or ("Recording transcribed and stored for human review." if transcription_used else "Recording stored for human review. No external transcription was used.")}


@app.get("/api/screening")
def list_screenings(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    query = select(VoiceScreening)
    if user.role == "candidate":
        own_ids = select(Candidate.candidate_id).where(Candidate.owner_user_id == user.user_id)
        query = query.where(VoiceScreening.candidate_id.in_(own_ids))
    elif user.role == "recruiter":
        own_jobs = select(Job.job_id).where(Job.owner_user_id == user.user_id)
        query = query.where(VoiceScreening.candidate_id.in_(applicant_ids(user)), or_(VoiceScreening.owner_user_id == user.user_id, VoiceScreening.job_id.in_(own_jobs)))
    rows = db.scalars(query.order_by(VoiceScreening.created_at.desc()).limit(100)).all()
    return [{"screening_id": row.screening_id, "candidate_id": row.candidate_id, "job_id": row.job_id,
             "transcript": row.transcript, "status": row.status, "assessment": row.assessment,
             "my_submission": row.owner_user_id == user.user_id,
             "has_audio": bool(row.audio_path)} for row in rows]


@app.get("/api/screening/{screening_id}/audio")
def get_screening_audio(
    screening_id: int,
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
):
    row = db.get(VoiceScreening, screening_id)
    if not row or not row.audio_path or not Path(row.audio_path).is_file():
        raise HTTPException(status_code=404, detail="Audio recording not found.")
    if user.role == "recruiter" and row.owner_user_id != user.user_id:
        if not row.job_id or not _job_access(user, _get_job(row.job_id, db)):
            raise HTTPException(status_code=403, detail="You cannot access this recording.")
    check_recruiter_profile(user, row.candidate_id, db, row.job_id)
    return FileResponse(row.audio_path, media_type="application/octet-stream", filename=Path(row.audio_path).name)


@app.post("/api/screening/{screening_id}/review")
def review_screening(
    screening_id: int,
    review: ScreeningReview,
    user: User = Depends(require_roles("hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(VoiceScreening, screening_id)
    if not row:
        raise HTTPException(status_code=404, detail="Screening record not found.")
    row.assessment = {**(row.assessment or {}), "human_review_required": False,
                      "human_score": review.score, "human_feedback": review.feedback, "reviewed_by": user.user_id}
    row.status = "reviewed"
    db.commit()
    return {"screening_id": row.screening_id, "status": row.status, "assessment": row.assessment}


@app.get("/api/approvals")
def list_approvals(
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> list[dict]:
    query = select(Approval)
    if user.role == "recruiter":
        query = query.where(Approval.requested_by == user.user_id)
    rows = db.scalars(query.order_by(Approval.created_at.desc()).limit(200)).all()
    return [{"approval_id": row.approval_id, "entity_type": row.entity_type, "entity_id": row.entity_id,
             "decision": row.decision, "notes": row.notes, "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]


@app.post("/api/approvals/{approval_id}/review")
def review_approval(
    approval_id: int,
    review: ApprovalReview,
    user: User = Depends(require_roles("hr_manager")),
    db: Session = Depends(get_db),
) -> dict:
    approval = db.get(Approval, approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if approval.decision != "pending":
        raise HTTPException(status_code=409, detail="This request has already been reviewed.")
    if approval.requested_by == user.user_id:
        raise HTTPException(status_code=409, detail="A reviewer cannot approve their own request.")
    if approval.entity_type == "job":
        job = _get_job(approval.entity_id, db)
        job.status = "active" if review.decision == "approved" else "rejected"
    approval.decision, approval.notes = review.decision, review.notes.strip()
    approval.reviewed_by, approval.reviewed_at = user.user_id, datetime.now(timezone.utc)
    db.commit()
    return {"approval_id": approval.approval_id, "decision": approval.decision, "entity_id": approval.entity_id}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if user.role == "candidate":
        candidate_ids = select(Candidate.candidate_id).where(Candidate.owner_user_id == user.user_id)
        active_job_ids = select(Job.job_id).where(Job.status == "active")
        return {
            "role": user.role, "candidates": db.scalar(select(func.count()).select_from(Candidate).where(Candidate.owner_user_id == user.user_id)) or 0,
            "jobs_open": db.scalar(select(func.count()).select_from(Job).where(Job.status == "active")) or 0,
            "applications": db.scalar(select(func.count()).select_from(Application).where(Application.candidate_id.in_(candidate_ids))) or 0,
            "interview_sessions": db.scalar(select(func.count()).select_from(InterviewSession).where(InterviewSession.user_id == user.user_id)) or 0,
            "matches": db.scalar(select(func.count()).select_from(CandidateMatch).where(CandidateMatch.candidate_id.in_(candidate_ids), CandidateMatch.job_id.in_(active_job_ids))) or 0,
        }
    job_filter = Job.owner_user_id == user.user_id if user.role == "recruiter" else text("1=1")
    job_count = db.scalar(select(func.count()).select_from(Job).where(job_filter)) or 0
    job_ids = select(Job.job_id).where(job_filter)
    if user.role == "recruiter":
        visible_candidates = applicant_ids(user).distinct()
        candidate_count = db.scalar(select(func.count()).select_from(visible_candidates.subquery())) or 0
    else:
        candidate_count = db.scalar(select(func.count()).select_from(Candidate)) or 0
    matches = db.scalar(select(func.count()).select_from(CandidateMatch).where(CandidateMatch.job_id.in_(job_ids)))
    counts = dict(db.execute(select(Application.status, func.count()).where(
        Application.job_id.in_(job_ids)).group_by(Application.status)).all())
    statuses = {stage.title(): counts.get(stage, 0)
                for stage in ("applied", "screened", "interview", "offered", "hired", "rejected", "withdrawn")}
    pending_query = select(func.count()).select_from(Approval).where(Approval.decision == "pending")
    interviews_query = select(func.count()).select_from(InterviewSession)
    screenings_query = select(func.count()).select_from(VoiceScreening).where(VoiceScreening.status == "pending_review")
    if user.role == "recruiter":
        pending_query = pending_query.where(Approval.requested_by == user.user_id)
        interviews_query = interviews_query.where(InterviewSession.job_id.in_(job_ids))
        screenings_query = screenings_query.where(or_(VoiceScreening.owner_user_id == user.user_id, VoiceScreening.job_id.in_(job_ids)))
    return {
        "role": user.role, "candidates": candidate_count, "jobs": job_count,
        "active_jobs": db.scalar(select(func.count()).select_from(Job).where(job_filter, Job.status == "active")) or 0,
        "pending_approvals": db.scalar(pending_query) or 0,
        "matches": matches or 0, "applications": sum(counts.values()), "interviews": db.scalar(interviews_query) or 0,
        "screenings_pending": db.scalar(screenings_query) or 0,
        "pipeline": statuses,
    }


@app.get("/api/reports/candidates.csv")
def download_candidate_report(
    job_id: int | None = None,
    user: User = Depends(require_roles("recruiter", "hr_manager")),
    db: Session = Depends(get_db),
) -> Response:
    query = select(Candidate)
    if job_id is not None:
        job = _get_job(job_id, db)
        if not _job_access(user, job):
            raise HTTPException(status_code=403, detail="You can only export a report for your own job.")
        if user.role == "hr_manager":
            matched = select(CandidateMatch.candidate_id).where(CandidateMatch.job_id == job_id)
            applied = select(Application.candidate_id).where(Application.job_id == job_id)
            query = query.where(Candidate.candidate_id.in_(matched.union(applied)))
    if user.role == "recruiter":
        query = query.where(Candidate.candidate_id.in_(applicant_ids(user, job_id)))
    candidates = db.scalars(query.order_by(Candidate.created_at.desc())).unique().all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Candidate", "Email", "Experience years", "Skills", "Job match score"])
    for candidate in candidates:
        score = ""
        if job_id:
            match = db.scalar(select(CandidateMatch).where(CandidateMatch.candidate_id == candidate.candidate_id, CandidateMatch.job_id == job_id))
            score = match.score if match else ""
        writer.writerow([candidate.name, candidate.email, candidate.experience_years if candidate.experience_years is not None else "", candidate.skills, score])
    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=candidate_report.csv"})


# Keep the durable M3 workflow separate from the earlier interview-practice routes.
from interview.api import make_router as make_interview_router
from db.api import make_router as make_operations_router
from ats.workflow import validate_start
app.include_router(make_interview_router(current_user, require_roles, validate_start))
app.include_router(make_operations_router(current_user, require_roles))
from app.services.milestone4 import make_analytics_router
from app.services.voice import create_voice_router
app.include_router(make_analytics_router(require_roles))
app.include_router(create_voice_router(current_user))
