"""Build a self-contained fictional showcase using only an in-memory SQLite database."""

import argparse
import json
import os
import random
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session


ROLES = [
    ("Backend Engineer", "Harborline Labs", ["Python", "SQL", "Docker", "FastAPI"],
     ["Kubernetes", "AWS"], 2, "Build and test Python services for a logistics platform. "
     "Design database queries, package APIs and work with the team on reliable releases."),
    ("Data Analyst", "Juniper Fields", ["SQL", "Microsoft Excel", "Data Analysis", "Microsoft Power BI"],
     ["Python", "Communication"], 1, "Turn store and inventory data into weekly dashboards. "
     "Reconcile reports and explain trends to the operations team."),
    ("Embedded Systems Engineer", "Kitebridge Instruments",
     ["Embedded Systems", "C Programming", "Electronics", "Git"], ["Python", "Internet of Things"], 2,
     "Develop sensor prototypes and test firmware against simulated readings. "
     "Document the results and review code with hardware engineers."),
]

PEOPLE = [
    ("Anika Rao", ["Python", "Git", "JavaScript", "Communication"], "B.Tech Computer Science", 2),
    ("Dev Mehta", ["Python", "SQL", "Docker", "FastAPI", "AWS"], "B.Tech Information Technology", 4),
    ("Meera Shah", ["SQL", "Microsoft Excel", "Data Analysis", "Microsoft Power BI", "Python"], "M.Sc Statistics", 3),
    ("Kabir Iyer", ["Embedded Systems", "C Programming", "Electronics", "Git", "Python"], "B.Tech Electronics", 3),
    ("Zoya Khan", ["Python", "SQL", "FastAPI", "Git"], "B.Sc Computer Science", 2),
    ("Ishaan Sen", ["SQL", "Microsoft Excel", "Tableau", "Data Analysis"], "B.Com Finance", 1),
    ("Tara Menon", ["Electronics", "C Programming", "Embedded Systems", "Internet of Things"], "B.Tech Electrical Engineering", 2),
    ("Neel Verma", ["JavaScript", "HTML", "CSS", "React"], "Diploma in Software Development", 1),
    ("Asha Pillai", ["Data Analysis", "Microsoft Excel", "Communication"], "B.Sc Mathematics", 1),
    ("Rohan Das", ["Python", "SQL", "Docker", "FastAPI", "Git", "Kubernetes"], "M.Tech Computer Science", 5),
    ("Nina Kapoor", ["C Programming", "Electronics", "Git", "Embedded Systems", "Internet of Things"], "B.E Electronics", 4),
    ("Arav Nair", ["Microsoft Excel", "SQL", "Microsoft Power BI", "Data Analysis", "Communication"], "BBA Analytics", 3),
]

# Job, profile, application stage, referral channel, fictional moderator rating out of five.
ATTEMPTS = [
    (1, 1, "applied", "Company portal", None),
    (1, 2, "offered", "LinkedIn", 4),
    (1, 5, "screened", "Referral", None),
    (1, 8, "rejected", "Company portal", None),
    (1, 10, "hired", "Naukri", 5),
    (1, 3, "interview", "LinkedIn", 3),
    (2, 3, "hired", "Referral", 5),
    (2, 6, "interview", "Naukri", 4),
    (2, 9, "applied", "Company portal", None),
    (2, 12, "offered", "LinkedIn", 4),
    (2, 1, "applied", "LinkedIn", None),
    (2, 5, "rejected", "Other", None),
    (3, 4, "interview", "Referral", 4),
    (3, 7, "screened", "Naukri", None),
    (3, 11, "offered", "LinkedIn", 5),
    (3, 2, "applied", "Company portal", None),
    (3, 8, "withdrawn", "Other", None),
    (3, 10, "rejected", "Naukri", None),
]


def _build(db: Session) -> dict:
    from app.models import Application, Candidate, CandidateMatch, Job, User, VoiceScreening
    from app.services.learning import build_learning_plan
    from app.services.matching import compare_candidate
    from app.services.milestone4 import _analytics
    from app.services.practice_bank import BANK

    staff = User(user_id=1, full_name="Example Recruiter", email="demo@example.invalid",
                 password_hash="", active=False, role="recruiter")
    db.add(staff)
    db.flush()
    jobs, profiles, applications = [], [], []
    for job_id, (title, company, required, preferred, years, description) in enumerate(ROLES, 1):
        jobs.append(dict(job_id=job_id, title=title, company=company, status="active",
                         required_skills=required, preferred_skills=preferred,
                         min_experience=years, education_requirement="Bachelor", description=description))
        db.add(Job(owner_user_id=1, **jobs[-1]))
    for person_id, (name, skills, education, years) in enumerate(PEOPLE, 1):
        profiles.append(dict(candidate_id=person_id, name=name, skills=skills,
                             education=education, experience_years=years))
        db.add(Candidate(candidate_id=person_id, name=name, skills=", ".join(skills),
                         profile_json={"skills": skills, "education": education, "experience_years": years},
                         education=education, experience_years=years, resume_path=""))
    db.flush()
    plans = {}
    for profile in profiles:
        cid = profile["candidate_id"]
        person = db.get(Candidate, cid)
        for posting in jobs:
            jid = posting["job_id"]
            plans[f"{cid}-{jid}"] = dict(candidate_id=cid, job_id=jid,
                                        **build_learning_plan(person, db.get(Job, jid)))
    for app_id, (jid, cid, status, source, grade) in enumerate(ATTEMPTS, 1):
        applications.append(dict(application_id=app_id, candidate_id=cid, job_id=jid, status=status, source=source))
        db.add(Application(reviewed_by=None if status in {"applied", "withdrawn"} else 1, **applications[-1]))
        match = compare_candidate(db.get(Candidate, cid), db.get(Job, jid))
        db.add(CandidateMatch(candidate_id=cid, job_id=jid, score=match["score"],
                              matched_skills=match["matched_skills"], missing_skills=match["missing_skills"],
                              explanation=match["explanation"]))
        if grade is not None:
            db.add(VoiceScreening(owner_user_id=1, candidate_id=cid, job_id=jid, status="reviewed",
                                  assessment={"human_score": grade}))
    db.flush()
    analytics = {str(key): _analytics(db, staff, key or None) for key in range(len(jobs) + 1)}
    quiz = []
    rng = random.Random(71)
    for tags, prompt, answer, distractors, explanation in BANK.values():
        options = [answer, *distractors]
        rng.shuffle(options)
        quiz.append(dict(tags=list(tags), prompt=prompt, answer=answer, options=options, explanation=explanation))
    return dict(jobs=jobs, profiles=profiles, applications=applications, analytics=analytics, plans=plans, quiz=quiz)


def showcase() -> dict:
    # Avoid loading any local .env, uploads or deployed database settings.
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    with TemporaryDirectory() as tmp, chdir(tmp), patch.dict(os.environ, DATABASE_URL="sqlite:///:memory:",
                                                            MATCH_EMBEDDING_MODEL="", STUDIO_MODE="demo"):
        from app.core.database import Base
        import app.models, db.models, interview.models  # Register the foreign-key targets.

        engine = create_engine("sqlite:///:memory:")
        try:
            Base.metadata.create_all(engine)
            with Session(engine) as session:
                return _build(session)
        finally:
            engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    path = parser.parse_args().output
    if path.suffix.lower() != ".json":
        parser.error("The output must be a JSON file.")
    data = showcase()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Fictional showcase written to {path} with {len(data['plans'])} plans and {len(data['quiz'])} questions.")


if __name__ == "__main__":
    main()
