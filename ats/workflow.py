"""Transactional imports and outbox delivery. Provider calls never own DB commits."""

from datetime import timedelta
from uuid import uuid4, uuid5, NAMESPACE_URL

from fastapi import HTTPException
from sqlalchemy import select, update, or_, and_
from sqlalchemy.exc import IntegrityError

from app.models import Candidate, Application, Job
from db.models import ATSCandidate, ATSApplication, ExportJob, SyncActivity, now
from interview.config import settings
from interview.models import InterviewReport, StudioSession


TARGET_CHANGED = "The ATS application changed. Verify the current role and assign a new interview before exporting."


def validate_start(db, user, candidate, ats_application_id=None, *, role=None):
    """Authorize both the person and exact application before creating a session."""
    if user.role == "candidate":
        permitted = candidate.owner_user_id == user.user_id
    elif user.role == "hr_manager":
        permitted = True
    else:
        permitted = db.scalar(select(ATSCandidate.id).where(
            ATSCandidate.candidate_id == candidate.candidate_id,
            ATSCandidate.owner_user_id == user.user_id)) is not None
        permitted = permitted or db.scalar(select(Application.application_id).join(Job).where(
            Application.candidate_id == candidate.candidate_id, Job.owner_user_id == user.user_id)) is not None
    if not permitted:
        raise HTTPException(404, "Candidate is not available to this account.")
    if ats_application_id is not None:
        target = db.get(ATSApplication, ats_application_id)
        mapping = db.get(ATSCandidate, target.ats_candidate_id) if target else None
        if (not mapping or mapping.candidate_id != candidate.candidate_id or
                target.provider != mapping.provider or target.mode != mapping.mode or
                target.owner_user_id != mapping.owner_user_id or
                (user.role == "recruiter" and target.owner_user_id != user.user_id)):
            raise HTTPException(404, "ATS application does not belong to this candidate and account.")
        if target.mode != settings.mode:
            raise HTTPException(409, "The ATS application mode must match the interview mode. Demo interviews cannot produce live exports.")
        if role is not None and role.strip() != target.role.strip():
            raise HTTPException(422, "Use the job role stored on the selected ATS application.")


def create_export(db, report, session):
    """Called in the same transaction as immutable report creation."""
    if not session.ats_application_id:
        return None
    existing = db.scalar(select(ExportJob).where(ExportJob.report_id == report.report_id))
    if existing:
        return existing
    target = db.get(ATSApplication, session.ats_application_id)
    mapping = db.get(ATSCandidate, target.ats_candidate_id) if target else None
    if (not target or not mapping or mapping.candidate_id != session.candidate_id or
            mapping.provider != target.provider or mapping.mode != target.mode or
            mapping.owner_user_id != target.owner_user_id):
        raise HTTPException(409, "The linked ATS application is unavailable.")
    if target.mode != session.mode:
        raise HTTPException(409, "The interview and ATS application modes differ; an export cannot be created.")
    if report.candidate_id != session.candidate_id:
        raise HTTPException(409, "The report does not belong to this interview candidate.")
    blocked = session.role.strip() != target.role.strip()
    job = ExportJob(report_id=report.report_id, owner_user_id=target.owner_user_id,
                    application_id=target.application_id, provider=target.provider, mode=target.mode,
                    external_application_id=target.external_id,
                    recommendation=report.snapshot["recommendation"],
                    operation_id=str(uuid5(NAMESPACE_URL, f"{report.report_id}:{target.provider}:{target.mode}:{target.external_id}")),
                    state="blocked" if blocked else ("pending" if target.mode == "demo" else "awaiting_approval"),
                    last_error=TARGET_CHANGED if blocked else "")
    db.add(job)
    if blocked:
        db.add(SyncActivity(owner_user_id=target.owner_user_id, provider=target.provider, mode=target.mode,
                            direction="export", status="blocked", summary="Application role changed during the interview.",
                            error=TARGET_CHANGED, details={"report_id": report.report_id}))
    return job


def import_candidates(db, user, provider, mode, client):
    """Upsert each valid person and their applications within the account scope."""
    from ats.base import ATSClientError, required_id
    from ats.factory import PROVIDERS
    if provider not in PROVIDERS or mode not in {"demo", "live"}:
        raise HTTPException(422, "Invalid ATS provider or mode.")
    if mode != settings.mode or getattr(client, "mode", mode) != mode or getattr(client, "provider", provider) != provider:
        raise HTTPException(409, "The adapter must match the selected provider and Studio mode.")
    created = updated = failed = 0
    safe_error = ""
    try:
        for item in client.list_candidates():
            try:
                if not isinstance(item, dict):
                    raise ValueError("invalid candidate record")
                external_id = required_id(item.get("external_id"))
                with db.begin_nested():
                    mapping = db.scalar(select(ATSCandidate).where(
                        ATSCandidate.owner_user_id == user.user_id, ATSCandidate.provider == provider,
                        ATSCandidate.mode == mode, ATSCandidate.external_id == external_id))
                    is_new = mapping is None
                    if is_new:
                        person = Candidate(name=str(item.get("name") or "Unnamed candidate")[:200],
                                           email=str(item.get("email") or "")[:320], resume_path="",
                                           profile_json={"source": provider})
                        db.add(person)
                        db.flush()
                        mapping = ATSCandidate(candidate_id=person.candidate_id, owner_user_id=user.user_id,
                                               provider=provider, mode=mode, external_id=external_id)
                        db.add(mapping)
                        db.flush()
                    else:
                        person = db.get(Candidate, mapping.candidate_id)
                        person.name = str(item.get("name") or person.name)[:200]
                        person.email = str(item.get("email") or person.email)[:320]
                    mapping.updated_at = now()
                    first_role = None
                    for application in item.get("applications", []):
                        application_id = required_id(application.get("external_id"), "application ID")
                        target = db.scalar(select(ATSApplication).where(
                            ATSApplication.owner_user_id == user.user_id, ATSApplication.provider == provider,
                            ATSApplication.mode == mode, ATSApplication.external_id == application_id))
                        if target and target.ats_candidate_id != mapping.id:
                            raise ValueError("application identity conflict")
                        if not target:
                            target = ATSApplication(ats_candidate_id=mapping.id, owner_user_id=user.user_id,
                                                    provider=provider, mode=mode, external_id=application_id)
                            db.add(target)
                        target.role = str(application.get("role") or "Unspecified role")[:240]
                        target.status = str(application.get("status") or "Imported")[:100]
                        target.updated_at = now()
                        first_role = first_role or target.role
                    if first_role:
                        mapping.role = first_role
                created += int(is_new)
                updated += int(not is_new)
            except (ValueError, TypeError, AttributeError, ATSClientError, IntegrityError):
                failed += 1
        state = "partial" if failed else "completed"
    except Exception as exc:
        safe_error = str(exc) if isinstance(exc, ATSClientError) else "Import interrupted. Check connection settings and retry."
        state = "partial" if created + updated else "failed"
    event = SyncActivity(owner_user_id=user.user_id, provider=provider, mode=mode, direction="import",
                         status=state, created_count=created, updated_count=updated,
                         summary=f"{created} created, {updated} updated, 0 skipped, {failed} failed records.",
                         error=safe_error, details={"failed_count": failed, "skipped_count": 0})
    db.add(event)
    db.commit()
    return event


def _matches_saved_target(db, job):
    """A refresh, profile deletion or changed role must never redirect delivery."""
    if job.application_id is None:
        return False
    report = db.get(InterviewReport, job.report_id, populate_existing=True)
    session = db.get(StudioSession, report.session_id, populate_existing=True) if report else None
    target = db.get(ATSApplication, job.application_id, populate_existing=True)
    mapping = db.get(ATSCandidate, target.ats_candidate_id, populate_existing=True) if target else None
    return bool(mapping and session and session.candidate_id is not None and
                mapping.candidate_id == report.candidate_id == session.candidate_id and
                session.ats_application_id == target.application_id and
                job.external_application_id == target.external_id and
                job.owner_user_id == target.owner_user_id == mapping.owner_user_id and
                job.provider == target.provider == mapping.provider and
                job.mode == target.mode == mapping.mode == session.mode == report.snapshot["mode"] and
                job.recommendation == report.snapshot["recommendation"] and
                target.role.strip() == report.snapshot["role"].strip())


def run_export(db, job_id, client=None):
    """Claim once, perform one write, and require reconciliation after ambiguity."""
    from ats import get_client
    from ats.base import ATSClientError
    timestamp = now()
    job = db.get(ExportJob, job_id)
    if not job:
        raise HTTPException(404, "Export not found.")
    if job.mode != settings.mode or getattr(client, "mode", job.mode) != job.mode:
        raise HTTPException(409, "This export belongs to a different application mode. Switch the server configuration before processing it.")
    db.execute(update(ExportJob).where(
        ExportJob.id == job_id, ExportJob.state == "in_progress",
        or_(ExportJob.lease_until < timestamp, ExportJob.lease_until.is_(None))
    ).values(state="uncertain", last_error="Worker lease expired; reconciliation is required.",
             lease_token=None, lease_until=None).execution_options(synchronize_session=False))
    db.commit()
    db.refresh(job)
    if job.state not in {"pending", "uncertain"}:
        return job
    if not _matches_saved_target(db, job):
        blocked = db.execute(update(ExportJob).where(
            ExportJob.id == job_id, ExportJob.state == job.state
        ).values(state="blocked", last_error=TARGET_CHANGED).execution_options(synchronize_session=False)).rowcount
        if blocked:
            db.add(SyncActivity(owner_user_id=job.owner_user_id, provider=job.provider, mode=job.mode,
                                direction="export", status="blocked", summary="The saved ATS target is no longer valid.",
                                error=TARGET_CHANGED, details={"export_id": job.id}))
        db.commit()
        db.refresh(job)
        return job
    was_uncertain = job.state == "uncertain"
    token = str(uuid4())
    eligible = or_(ExportJob.mode == "demo", and_(ExportJob.mode == "live",
                    ExportJob.approved_at.is_not(None), ExportJob.approved_by.is_not(None)))
    claimed = db.execute(update(ExportJob).where(ExportJob.id == job_id, ExportJob.state == job.state,
        ExportJob.mode == settings.mode, eligible).values(
        state="in_progress", lease_token=token, lease_until=timestamp + timedelta(minutes=5),
        attempts=ExportJob.attempts + 1, last_attempt_at=timestamp, updated_at=timestamp)
        .execution_options(synchronize_session=False)).rowcount
    db.commit()
    if not claimed:
        db.refresh(job)
        return job
    db.refresh(job)
    owned_client = client is None
    new_state, error = "failed", ""
    try:
        client = client or get_client(job.provider, job.mode)
        if was_uncertain:
            reconciled = client.reconcile_export(job.external_application_id, job.recommendation, job.operation_id)
            if reconciled is True:
                new_state = "delivered"
            elif reconciled is False:
                # False must positively establish that no provider write happened.
                new_state = "pending"
                error = "Provider confirmed no delivery. Safe to run again."
            else:
                new_state = "uncertain"
                error = "Delivery cannot be confirmed automatically. Reconcile with the ATS before another write."
        elif job.mode == "demo" and job.simulate_failure_once:
            new_state = "failed"
            error = "Simulated temporary connection failure. Retry this demo export."
        else:
            receipt = client.export_outcome(job.external_application_id, job.recommendation, job.operation_id)
            if not isinstance(receipt, dict) or receipt.get("delivered") is not True:
                raise ATSClientError("invalid_confirmation", "Provider did not confirm delivery; reconciliation is required.", ambiguous=True)
            new_state = "delivered"
    except ATSClientError as exc:
        # A failed reconciliation read can never establish that a past write failed.
        new_state = "uncertain" if was_uncertain or exc.ambiguous else "failed"
        error = str(exc)
    except Exception:
        new_state = "uncertain"
        error = "Delivery interrupted. Reconciliation is required before resending."
    finally:
        if owned_client and hasattr(client, "close"):
            client.close()
    finished = db.execute(update(ExportJob).where(ExportJob.id == job_id,
        ExportJob.state == "in_progress", ExportJob.lease_token == token).values(
        state=new_state, last_error=error, simulate_failure_once=False, lease_token=None,
        lease_until=None, updated_at=now(), completed_at=now() if new_state == "delivered" else None)
        .execution_options(synchronize_session=False)).rowcount
    if finished:
        db.add(SyncActivity(owner_user_id=job.owner_user_id, provider=job.provider, mode=job.mode,
                            direction="export", status=new_state, summary=f"Export attempt {job.attempts}: {new_state}.",
                            error=error, details={"export_id": job.id, "operation_id": job.operation_id}))
    db.commit()
    db.refresh(job)
    return job


def run_pending(db, limit=20):
    ids = db.scalars(select(ExportJob.id).where(ExportJob.mode == settings.mode,
        or_(ExportJob.mode == "demo", and_(ExportJob.approved_at.is_not(None), ExportJob.approved_by.is_not(None))),
        or_(ExportJob.state == "pending", (ExportJob.state == "in_progress") &
            or_(ExportJob.lease_until < now(), ExportJob.lease_until.is_(None))))
        .order_by(ExportJob.created_at).limit(limit)).all()
    for job_id in ids:
        run_export(db, job_id)
    return len(ids)
