"""Recruiter-only Studio candidates, integration controls and delivery history."""

from datetime import timedelta
from collections import defaultdict
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, or_, update
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.models import Candidate, Application, Job
from db.models import ATSCandidate, ATSApplication, ExportJob, InterviewInvitation, SyncActivity, now
from ats.workflow import import_candidates, run_export, validate_start
from interview.config import settings
from interview.models import StudioSession
from interview.service import access_session, audit

PROVIDERS = ("greenhouse", "lever", "workday", "zoho")


class CandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(default="", max_length=320)
    role: str = Field(default="", max_length=240)


class SyncInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["demo", "live"] | None = None


class InvitationClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=128)


def visible(query, model, user):
    return query if user.role == "hr_manager" else query.where(model.owner_user_id == user.user_id)


def candidate_dict(db, candidate, user):
    mappings = db.scalars(visible(select(ATSCandidate).where(ATSCandidate.candidate_id == candidate.candidate_id), ATSCandidate, user)).all()
    applications = db.scalars(select(ATSApplication).where(ATSApplication.ats_candidate_id.in_([m.id for m in mappings]))).all()
    return profile_view(candidate, mappings, applications)


def profile_view(candidate, mappings, applications):
    return {"candidate_id": candidate.candidate_id, "name": candidate.name, "email": candidate.email,
            "linked": candidate.owner_user_id is not None,
            "role": mappings[0].role if mappings else "", "ats_source": mappings[0].provider if mappings else "local",
            "updated_at": (mappings[0].updated_at if mappings else candidate.created_at),
            "applications": [{"id": a.application_id, "external_id": a.external_id, "role": a.role,
                              "status": a.status, "provider": a.provider, "mode": a.mode} for a in applications]}


def activity_dict(row):
    result = {k: getattr(row, k) for k in ("id", "provider", "mode", "direction", "status", "created_at", "summary", "created_count", "updated_count", "error")}
    result.update(skipped_count=(row.details or {}).get("skipped_count", 0), failed_count=(row.details or {}).get("failed_count", 0))
    return result


def export_dict(row):
    result = {k: getattr(row, k) for k in ("id", "report_id", "provider", "mode", "state", "attempts", "application_id", "external_application_id", "last_error", "created_at", "updated_at", "approved_at", "last_attempt_at", "completed_at")}
    result.update(status=row.state, attempt_count=row.attempts)
    return result


def make_router(current_user, require_roles):
    router = APIRouter(prefix="/api/studio", tags=["Milestone 3 operations"])
    staff = require_roles("recruiter", "hr_manager")

    def provider_operator(user=Depends(staff)):
        """Self-registration must never grant access to the organization's shared credentials."""
        if settings.mode == "live" and user.user_id not in settings.live_staff_ids:
            raise HTTPException(403, "An administrator must enable your account in STUDIO_LIVE_STAFF_IDS for live ATS access.")
        return user

    @router.post("/sessions/{session_id}/invite")
    def invite(session_id: UUID, db=Depends(get_db), user=Depends(staff)):
        """Issue an expiring profile claim code. Reissuing replaces the previous digest."""
        session = access_session(db, str(session_id), user, recruiter_only=True)
        candidate = db.get(Candidate, session.candidate_id) if session.candidate_id else None
        if not candidate or candidate.owner_user_id is not None or session.status == "completed":
            raise HTTPException(409, "Choose an unfinished interview on an unlinked candidate profile.")
        validate_start(db, user, candidate)
        if session.mode != settings.mode:
            raise HTTPException(409, "This interview belongs to another Studio mode.")
        code = token_urlsafe(24)
        issued = now()
        expires = issued + timedelta(hours=24)
        values = dict(candidate_id=candidate.candidate_id, issued_by=user.user_id,
                      code_digest=sha256(code.encode()).hexdigest(), created_at=issued,
                      expires_at=expires, claimed_at=None)
        changed = db.execute(update(InterviewInvitation).where(
            InterviewInvitation.session_id == session.session_id,
            InterviewInvitation.claimed_at.is_(None)).values(**values)).rowcount
        if not changed:
            db.add(InterviewInvitation(session_id=session.session_id, **values))
        audit(db, session, "invitation_issued", issued_by=user.user_id)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "The invitation changed. Reload the candidate before issuing another code.") from None
        return {"code": code, "expires_at": expires}

    @router.post("/invitations/claim")
    def claim(body: InvitationClaim, db=Depends(get_db), user=Depends(require_roles("candidate"))):
        """Bind a profile to one signed-in candidate without trusting a supplied profile ID."""
        digest = sha256(body.code.encode()).hexdigest()
        valid = (InterviewInvitation.code_digest == digest, InterviewInvitation.claimed_at.is_(None),
                 InterviewInvitation.expires_at > now())
        invitation = db.scalar(select(InterviewInvitation).where(*valid))
        invalid = HTTPException(409, "This code is invalid, expired, already used, or belongs to another email.")
        if not invitation:
            raise invalid
        session = db.get(StudioSession, invitation.session_id)
        candidate = db.get(Candidate, invitation.candidate_id)
        if (not candidate or candidate.owner_user_id is not None or not session or
                session.mode != settings.mode or session.status == "completed" or
                session.candidate_id != candidate.candidate_id or
                (candidate.email.strip() and candidate.email.strip().casefold() != user.email.strip().casefold())):
            raise invalid
        consumed = db.execute(update(InterviewInvitation).where(*valid)
            .values(claimed_at=now()).execution_options(synchronize_session=False)).rowcount
        linked = consumed and db.execute(update(Candidate).where(
            Candidate.candidate_id == invitation.candidate_id, Candidate.owner_user_id.is_(None),
            Candidate.email == candidate.email).values(owner_user_id=user.user_id)
            .execution_options(synchronize_session=False)).rowcount
        if not linked:
            db.rollback()
            raise invalid
        audit(db, session, "invitation_claimed", claimed_by=user.user_id)
        db.commit()
        return {"session_id": session.session_id, "message": "Profile linked. Your assigned interviews are ready."}

    @router.get("/candidates")
    def candidates(db=Depends(get_db), user=Depends(current_user)):
        if user.role == "candidate":
            rows = db.scalars(select(Candidate).where(Candidate.owner_user_id == user.user_id)).all()
            # Candidate output never exposes provider IDs or ATS state.
            return [{"candidate_id": c.candidate_id, "name": c.name, "email": c.email, "role": "", "applications": []} for c in rows]
        query = select(Candidate)
        if user.role != "hr_manager":
            imported = select(ATSCandidate.candidate_id).where(ATSCandidate.owner_user_id == user.user_id)
            applied = select(Application.candidate_id).join(Job).where(Job.owner_user_id == user.user_id)
            query = query.where(or_(Candidate.candidate_id.in_(imported), Candidate.candidate_id.in_(applied)))
        people = db.scalars(query.order_by(Candidate.candidate_id.desc())).all()
        identities, applications = defaultdict(list), defaultdict(list)
        scope = visible(select(ATSCandidate), ATSCandidate, user)
        for mapping, target in db.execute(scope.outerjoin(ATSApplication).add_columns(ATSApplication)
                                           .order_by(ATSCandidate.id, ATSApplication.application_id)):
            group = identities[mapping.candidate_id]
            if not group or group[-1].id != mapping.id:
                group.append(mapping)
            if target is not None:
                applications[mapping.candidate_id].append(target)
        return [profile_view(c, identities[c.candidate_id], applications[c.candidate_id]) for c in people]

    @router.post("/candidates", status_code=201)
    def create_candidate(body: CandidateInput, db=Depends(get_db), user=Depends(staff)):
        candidate = Candidate(name=body.name, email=body.email, resume_path="", profile_json={"source": "local"})
        db.add(candidate)
        db.flush()
        db.add(ATSCandidate(candidate_id=candidate.candidate_id, owner_user_id=user.user_id, provider="local", mode=settings.mode,
                            external_id=str(uuid4()), role=body.role))
        db.commit()
        return candidate_dict(db, candidate, user)

    @router.get("/candidates/{candidate_id}")
    def candidate_detail(candidate_id: int, db=Depends(get_db), user=Depends(staff)):
        candidate = db.get(Candidate, candidate_id)
        if not candidate:
            raise HTTPException(404, "Candidate not found.")
        validate_start(db, user, candidate)
        return candidate_dict(db, candidate, user)

    @router.patch("/candidates/{candidate_id}")
    def edit_candidate(candidate_id: int, body: CandidateInput, db=Depends(get_db), user=Depends(staff)):
        candidate = db.get(Candidate, candidate_id)
        if not candidate:
            raise HTTPException(404, "Candidate not found.")
        validate_start(db, user, candidate)
        # Application review access does not grant edit rights to a shared resume.
        mapping = db.scalar(visible(select(ATSCandidate).where(
            ATSCandidate.candidate_id == candidate_id, ATSCandidate.provider == "local",
            ATSCandidate.mode == settings.mode), ATSCandidate, user))
        if not mapping or candidate.owner_user_id is not None:
            raise HTTPException(403, "Only locally created Studio profiles can be edited here.")
        candidate.name, candidate.email, mapping.role = body.name, body.email, body.role
        mapping.updated_at = now()
        db.commit()
        return candidate_dict(db, candidate, user)

    @router.get("/integrations")
    def integrations(db=Depends(get_db), user=Depends(staff)):
        from ats import get_client
        result = []
        mode = settings.mode
        for provider in PROVIDERS:
            client = get_client(provider, mode)
            try:
                caps = client.capabilities()
                events = select(SyncActivity).where(SyncActivity.provider == provider,
                    SyncActivity.mode == mode, SyncActivity.owner_user_id == user.user_id
                ).order_by(SyncActivity.id.desc()).limit(1)
                tested = db.scalar(events.where(SyncActivity.direction == "connection"))
                synced = db.scalar(events.where(SyncActivity.direction == "import", SyncActivity.status == "completed"))
                connection = "Not tested"
                if tested:
                    connection = ("Demo tested" if mode == "demo" else "Read access verified") if tested.status == "completed" else "Test failed"
                status = ("Demo" if mode == "demo" else
                          "Not configured" if not caps.get("configured") else
                          "Needs attention" if connection == "Test failed" else "Ready")
                result.append({"provider": provider, "name": "Zoho Recruit" if provider == "zoho" else provider.title(), "mode": mode,
                               "configured": caps.get("configured", False), "capabilities": caps,
                               "status": status, "connection_status": connection,
                               "last_sync": synced.created_at if synced else None, "requirements": caps.get("requirements", []),
                               "detail": " ".join(caps.get("notes", []))})
            finally:
                if hasattr(client, "close"):
                    client.close()
        return result

    def provider_client(provider, body):
        from ats import get_client
        if provider not in PROVIDERS:
            raise HTTPException(404, "Unknown ATS provider.")
        if body and body.mode is not None and body.mode != settings.mode:
            raise HTTPException(409, "An ATS request cannot override the server's Studio mode.")
        return get_client(provider, settings.mode)

    @router.post("/integrations/{provider}/test")
    def test_connection(provider: str, body: SyncInput | None = None, db=Depends(get_db), user=Depends(provider_operator)):
        from ats.base import ATSClientError
        client = provider_client(provider, body)
        try:
            result = client.test_connection()
            event = SyncActivity(owner_user_id=user.user_id, provider=provider, mode=settings.mode, direction="connection",
                                 status="completed", summary="Connection test completed.")
            db.add(event)
            db.commit()
            return {"status": "completed", "message": result["message"], "result": result}
        except ATSClientError as exc:
            db.add(SyncActivity(owner_user_id=user.user_id, provider=provider, mode=settings.mode, direction="connection",
                                status="failed", summary="Connection test failed.", error=str(exc)))
            db.commit()
            raise HTTPException(422, str(exc)) from exc
        finally:
            if hasattr(client, "close"):
                client.close()

    @router.post("/integrations/{provider}/sync")
    def sync(provider: str, body: SyncInput | None = None, db=Depends(get_db), user=Depends(provider_operator)):
        client = provider_client(provider, body)
        try:
            return activity_dict(import_candidates(db, user, provider, settings.mode, client))
        finally:
            if hasattr(client, "close"):
                client.close()

    @router.get("/activity")
    def activity(db=Depends(get_db), user=Depends(staff)):
        rows = db.scalars(visible(select(SyncActivity), SyncActivity, user).order_by(SyncActivity.id.desc()).limit(200))
        return [activity_dict(row) for row in rows]

    @router.get("/exports")
    def exports(db=Depends(get_db), user=Depends(staff)):
        rows = db.scalars(visible(select(ExportJob), ExportJob, user).order_by(ExportJob.created_at.desc()))
        return [export_dict(row) for row in rows]

    def owned_job(db, user, job_id):
        job = db.scalar(visible(select(ExportJob).where(ExportJob.id == job_id), ExportJob, user))
        if not job:
            raise HTTPException(404, "Export not found.")
        if job.mode != settings.mode:
            raise HTTPException(409, "Switch the server to the export's original Studio mode first.")
        return job

    def queue_job(db, job, expected_state, **changes):
        # Compare-and-set ensures that a stale browser cannot overwrite another
        # worker's lease or return an already delivered job to the queue.
        db.execute(update(ExportJob).where(
            ExportJob.id == job.id, ExportJob.state == expected_state, ExportJob.mode == settings.mode
        ).values(state="pending", updated_at=now(), **changes).execution_options(synchronize_session=False))
        db.commit()
        db.refresh(job)

    @router.post("/exports/{job_id}/approve")
    def approve(job_id: str, db=Depends(get_db), user=Depends(provider_operator)):
        job = owned_job(db, user, job_id)
        if job.state == "awaiting_approval":
            queue_job(db, job, "awaiting_approval", approved_by=user.user_id, approved_at=now())
        return export_dict(job)

    @router.post("/exports/{job_id}/retry")
    def retry(job_id: str, db=Depends(get_db), user=Depends(provider_operator)):
        job = owned_job(db, user, job_id)
        if job.state == "failed":
            queue_job(db, job, "failed")
        elif job.state == "uncertain":
            return export_dict(run_export(db, job.id))
        elif job.state not in {"pending", "delivered"}:
            raise HTTPException(409, "This export cannot be retried in its current state.")
        return export_dict(job)

    @router.post("/exports/{job_id}/run")
    def run(job_id: str, db=Depends(get_db), user=Depends(provider_operator)):
        job = owned_job(db, user, job_id)
        return export_dict(run_export(db, job.id))

    return router
