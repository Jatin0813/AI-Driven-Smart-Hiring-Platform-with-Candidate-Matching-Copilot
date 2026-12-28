"""Staff analytics built from application records. No endpoints change hiring decisions."""

import csv
import io
import re
from collections import Counter
from math import isfinite

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, load_only

from app.core.database import get_db
from app.models import Application, Candidate, CandidateMatch, Job, User, VoiceScreening
from app.services.matching import normalize_skills
from interview.config import evaluation_mode
from interview.models import InterviewReport, StudioSession


MATCH_THRESHOLD = 70
PROGRESSED = {"screened", "interview", "offered", "hired"}
EXCLUDED = {"rejected", "withdrawn"}
LEVELS = (
    ("Diploma", r"diploma|associate(?:s|'s)?"),
    ("Bachelor", r"bachelors?|b\s*(?:tech|sc|com|ba|ca|arch|ed)|b\s+[ae]|be|llb"),
    ("Master", r"masters?|m\s*(?:tech|sc|com|ba|ca|arch|ed)|m\s+[ae]|llm"),
    ("Doctorate", r"doctorate|doctoral|ph\s*d|d\s*phil"),
)


def _qualification(text: str) -> int | None:
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.casefold())
    return next((i for i in reversed(range(len(LEVELS)))
                 if re.search(r"\b(?:" + LEVELS[i][1] + r")\b", cleaned)), None)


def _education(record: str, minimum: str) -> tuple[int | None, str]:
    if not minimum:
        return 100, "No minimum qualification. All applicants meet this criterion."
    needed, given = _qualification(minimum), _qualification(record)
    if needed is None or given is None:
        return None, f"Check the qualification manually against {minimum}."
    return (100 if given >= needed else 0,
            f"{LEVELS[given][0]} detected. Minimum level is {LEVELS[needed][0]}. Verify completion.")


def _interviews(db: Session, selected: list[Job], jobs: list[Job]) -> dict:
    """Prefer a job-linked human review. Studio has role text, so require a unique role and owner."""
    grades = {}
    job_ids = [j.job_id for j in selected]
    if not job_ids:
        return grades
    reviews = select(VoiceScreening.job_id, VoiceScreening.candidate_id,
                     VoiceScreening.assessment["human_score"].as_float()).where(
                         VoiceScreening.job_id.in_(job_ids), VoiceScreening.status == "reviewed"
                     ).order_by(VoiceScreening.screening_id.desc())
    for job_id, candidate_id, score in db.execute(reviews):
        if isinstance(score, (int, float)) and 1 <= score <= 5:
            grades.setdefault((job_id, candidate_id), (score * 20, f"Moderator screening · {score:g}/5"))

    roles = Counter((j.owner_user_id, j.title.casefold().strip()) for j in jobs)
    unambiguous = {(j.owner_user_id, j.title.casefold().strip()): j.job_id for j in selected
                   if roles[j.owner_user_id, j.title.casefold().strip()] == 1}
    if not unambiguous:
        return grades
    reports = select(
        StudioSession.recruiter_id, StudioSession.candidate_id, StudioSession.role, StudioSession.mode,
        StudioSession.model, InterviewReport.snapshot["final_score"].as_float(),
    ).join(InterviewReport, InterviewReport.session_id == StudioSession.session_id).where(
        StudioSession.status == "completed",
        StudioSession.recruiter_id.in_({j.owner_user_id for j in selected}),
        StudioSession.candidate_id.in_(select(Application.candidate_id).where(Application.job_id.in_(job_ids))),
    ).order_by(InterviewReport.created_at.desc(), InterviewReport.report_id)
    for owner, candidate_id, title, mode, model, score in db.execute(reports):
        job_id = unambiguous.get((owner, title.casefold().strip()))
        if (job_id and evaluation_mode(mode, model) in {"local", "live"}
                and isinstance(score, (int, float)) and 0 <= score <= 10):
            grades.setdefault((job_id, candidate_id), (score * 10, f"Studio interview · {score:g}/10"))
    return grades


def _rank(application: Application, job: Job, candidate: Candidate, interviews: dict) -> dict:
    profile = candidate.profile_json or {}
    skills = normalize_skills(profile.get("skills") or (candidate.skills or "").split(","))
    owned = {s.casefold() for s in skills}
    required = normalize_skills(job.required_skills)
    missing = [s for s in required if s.casefold() not in owned]
    if not required:
        skill_score, skill_note = None, "No required skills listed. Check this posting."
    elif not skills:
        skill_score, skill_note = None, "No profile skills recorded. Verify with the candidate."
    else:
        skill_score = 100 * (len(required) - len(missing)) / len(required)
        skill_note = ("Missing from profile · " + ", ".join(missing) if missing else
                      f"All {len(required)} required skills appear in the profile.")
    years = candidate.experience_years
    if years is None:
        years = profile.get("experience_years")
    if not job.min_experience:
        experience, experience_note = 100, "No minimum experience. All applicants meet this criterion."
    elif isinstance(years, (float, int)) and isfinite(years) and years >= 0:
        experience = min(100, 100 * years / job.min_experience)
        experience_note = f"{years:g} years recorded against a minimum of {job.min_experience}."
    else:
        experience, experience_note = None, "Years of experience need verification."
    education, education_note = _education(str(profile.get("education") or candidate.education or ""),
                                            (job.education_requirement or "").strip())
    interview, interview_note = interviews.get(
        (job.job_id, candidate.candidate_id), (None, "No eligible screening or role-specific interview yet."))
    pieces = [
        ("Skills", 40, skill_score, skill_note),
        ("Experience", 30, experience, experience_note),
        ("Education", 20, education, education_note),
        ("Interview", 10, interview, interview_note),
    ]
    available = sum(weight for _, weight, score, _ in pieces if score is not None)
    points = sum(weight * score / 100 for _, weight, score, _ in pieces if score is not None)
    components = [{"label": label, "score": round(score, 2) if score is not None else None,
                   "weight": weight, "note": note} for label, weight, score, note in pieces]
    return {
        "application_id": application.application_id, "job_id": job.job_id, "job_title": job.title,
        "candidate_name": candidate.name or f"Profile #{candidate.candidate_id}",
        "candidate_id": candidate.candidate_id, "status": application.status,
        "source": application.source or "Unknown",
        "skill_score": components[0]["score"], "experience_score": components[1]["score"],
        "education_score": components[2]["score"], "interview_score": components[3]["score"],
        "components": components, "coverage": available, "final_score": round(points, 2) if available else None,
    }


def _percent(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 1) if denominator else None


def _series(counts: Counter) -> list[dict]:
    return [{"label": key, "count": value} for key, value in
            sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].casefold()))]


def _analytics(db: Session, user: User, job_id: int | None, summary_only: bool = False) -> dict:
    scope = select(Job).options(load_only(Job.job_id, Job.owner_user_id, Job.title, Job.company,
                                        Job.status, Job.min_experience, Job.education_requirement, Job.required_skills))
    if user.role == "recruiter":
        scope = scope.where(Job.owner_user_id == user.user_id)
    jobs = list(db.scalars(scope.order_by(Job.job_id.desc())))
    selected = [j for j in jobs if job_id is None or j.job_id == job_id]
    if job_id is not None and not selected:
        raise HTTPException(404, "This posting is unavailable in your workspace.")
    by_job = {j.job_id: j for j in selected}

    # One scoped read for all application stages and saved comparisons. No per-applicant SQL.
    query = select(Application, CandidateMatch.score).outerjoin(
        CandidateMatch, and_(CandidateMatch.job_id == Application.job_id,
                             CandidateMatch.candidate_id == Application.candidate_id)
    ).where(Application.job_id.in_(by_job.keys())).options(load_only(
        Application.job_id, Application.candidate_id, Application.application_id,
        Application.status, Application.source, Application.reviewed_by))
    records = db.execute(query).all()
    counts = Counter(a.status for a, _ in records)
    n = len(records)
    shortlist = sum(counts[s] for s in PROGRESSED)
    interviewed = shortlist - counts["screened"]
    selected_count = counts["offered"] + counts["hired"]
    # This is observational agreement, never a substitute for independently labelled evaluation.
    checked = [(score >= MATCH_THRESHOLD) == (a.status in PROGRESSED) for a, score in records
               if score is not None and a.reviewed_by is not None
               and (a.status in PROGRESSED or a.status == "rejected")]
    kpis = {
        "applications": n, "shortlisted": shortlist, "rejected": counts["rejected"],
        "active_jobs": sum(j.status == "active" for j in selected), "hired": counts["hired"],
        "withdrawn": counts["withdrawn"], "match_sample": len(checked),
        "match_accuracy": _percent(sum(checked), len(checked)), "match_threshold": MATCH_THRESHOLD,
        "hiring_success_rate": _percent(counts["hired"], n),
    }
    if summary_only:
        return {"kpis": kpis}
    skills = Counter()
    for job in selected:
        if job.status == "active":
            skills.update(normalize_skills(job.required_skills))
    active = [a for a, _ in records if a.status not in EXCLUDED]
    rankings = []
    if active:
        candidates = db.scalars(select(Candidate).options(load_only(
            Candidate.candidate_id, Candidate.name, Candidate.experience_years, Candidate.skills,
            Candidate.education, Candidate.profile_json
        )).where(Candidate.candidate_id.in_({a.candidate_id for a in active})))
        candidates_by_id = {person.candidate_id: person for person in candidates}
        interviews = _interviews(db, selected, jobs)
        rankings = [_rank(a, by_job[a.job_id], candidates_by_id[a.candidate_id], interviews) for a in active
                    if a.candidate_id in candidates_by_id]
        rankings.sort(key=lambda r: (r["final_score"] is None, -(r["final_score"] or 0), r["application_id"]))
    return {
        "kpis": kpis,
        "jobs": [{"job_id": j.job_id, "title": j.title, "company": j.company, "status": j.status} for j in jobs],
        "sources": _series(Counter(a.source or "Unknown" for a, _ in records)),
        "skills": _series(skills),
        "funnel": [{"label": "Applied", "count": n}, {"label": "Shortlisted", "count": shortlist},
                   {"label": "Interview or later", "count": interviewed},
                   {"label": "Selected", "count": selected_count}],
        "rankings": rankings,
    }


def _safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def make_analytics_router(require_roles):
    router = APIRouter()
    staff = require_roles("recruiter", "hr_manager")

    @router.get("/api/analytics")
    def analytics(job_id: int | None = None, summary_only: bool = False, user: User = Depends(staff),
                  db: Session = Depends(get_db)) -> dict:
        return _analytics(db, user, job_id, summary_only)

    @router.get("/api/analytics/rankings.csv")
    def ranking_csv(job_id: int | None = None, user: User = Depends(staff), db: Session = Depends(get_db)):
        report = _analytics(db, user, job_id)
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(["Application ID", "Profile ID", "Candidate", "Job ID", "Job", "Stage", "Source",
                         "Skills % (40)", "Experience % (30)", "Education % (20)", "Interview % (10)",
                         "Weighted points", "Assessed weight", "Review status"])
        keys = ("application_id", "candidate_id", "candidate_name", "job_id", "job_title", "status", "source",
                "skill_score", "experience_score", "education_score", "interview_score", "final_score", "coverage")
        for row in report["rankings"]:
            writer.writerow([*(_safe_cell(row[key]) for key in keys),
                             "All criteria assessed" if row["coverage"] == 100 else "Provisional"])
        return Response(out.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": "attachment; filename=applicant_rankings.csv", "Cache-Control": "no-store"})

    return router
