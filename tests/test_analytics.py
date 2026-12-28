"""Synthetic evidence for role boundaries, rankings, funnel, exports and missing data."""

import csv
import io

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app, current_user
from app.models import Application, Candidate, CandidateMatch, Job, User, VoiceScreening
from app.services.milestone4 import _education
from interview.models import InterviewReport, StudioSession


@pytest.fixture
def analytics_db(client):
    # Keep these cohorts separate from any other suite's applications.
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    try:
        with Session(engine, expire_on_commit=False) as db:
            user = User(user_id=42, role="recruiter")
            app.dependency_overrides[get_db] = lambda: db
            app.dependency_overrides[current_user] = lambda: user
            yield client, db, user
    finally:
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_recruiter_analytics_and_csv_are_scoped_and_read_only(analytics_db):
    client, db, user = analytics_db
    empty = client.get("/api/analytics").json()
    assert empty["kpis"]["match_accuracy"] is None
    assert empty["kpis"]["hiring_success_rate"] is None
    assert empty["rankings"] == []
    db.add_all([
        Job(job_id=1, title="Developer", description="Example", min_experience=4, status="active",
            required_skills=["Python", "python", "SQL"], education_requirement="Bachelor", owner_user_id=42),
        Job(job_id=2, title="Unrelated", description="Another role", status="active",
            required_skills=["Excel"], owner_user_id=52),
        Candidate(candidate_id=1, name="=Test", resume_path="test", education="B.Tech in IT",
                  experience_years=2, skills="SQL"),
        Candidate(candidate_id=2, name="Taylor", resume_path="test", education="B.Sc", skills="SQL,Python"),
        Candidate(candidate_id=3, name="Hidden", resume_path="test"),
        Candidate(candidate_id=4, name="Other employer", resume_path="test"),
        Application(application_id=1, job_id=1, candidate_id=1, source="Referral", status="hired", reviewed_by=42),
        Application(application_id=2, job_id=1, candidate_id=2, source="Referral", status="applied"),
        Application(application_id=3, job_id=1, candidate_id=3, status="rejected", reviewed_by=42),
        Application(application_id=4, job_id=2, candidate_id=4, source="LinkedIn", status="applied"),
        CandidateMatch(candidate_id=1, job_id=1, score=71),
        CandidateMatch(candidate_id=3, job_id=1, score=95),
        VoiceScreening(owner_user_id=42, job_id=1, candidate_id=1, assessment={"human_score": 4}, status="reviewed"),
    ])
    db.commit()
    data = client.get("/api/analytics").json()
    k = data["kpis"]
    assert client.get("/api/analytics?summary_only=true").json() == {"kpis": k}
    assert k["applications"] == 3 and k["active_jobs"] == k["shortlisted"] == k["rejected"] == 1
    assert k["hiring_success_rate"] == 33.3 and k["match_sample"] == 2 and k["match_accuracy"] == 50
    assert [s["count"] for s in data["funnel"]] == [3, 1, 1, 1]
    assert data["sources"] == [{"label": "Referral", "count": 2}, {"label": "Unknown", "count": 1}]
    assert [s["count"] for s in data["skills"]] == [1, 1]
    first, second = data["rankings"]
    assert first["candidate_id"] == 1 and first["final_score"] == 63  # 20 + 15 + 20 + 8
    assert [c["weight"] for c in first["components"]] == [40, 30, 20, 10]
    assert first["interview_score"] == 80 and first["coverage"] == 100
    assert second["interview_score"] is None and second["experience_score"] is None
    assert second["final_score"] == 60 and second["coverage"] == 60
    export = client.get("/api/analytics/rankings.csv?job_id=1")
    assert export.status_code == 200 and export.headers["cache-control"] == "no-store"
    rows = list(csv.reader(io.StringIO(export.text)))
    assert len(rows) == 3 and rows[1][2] == "'=Test" and rows[2][-1] == "Provisional"
    assert "Other employer" not in export.text
    for route in ["/api/analytics", "/api/analytics/rankings.csv"]:
        assert client.get(route + "?job_id=2").status_code == 404
    user.role = "candidate"
    for route in ["/api/analytics", "/api/analytics/rankings.csv"]:
        assert client.get(route).status_code == 403
    user.role = "hr_manager"
    assert client.get("/api/analytics").json()["kpis"]["applications"] == 4
    assert client.get("/api/analytics?job_id=2").json()["rankings"][0]["candidate_id"] == 4


def test_only_eligible_interview_scores_are_visible(analytics_db):
    client, db, _ = analytics_db
    db.add_all([
        Job(job_id=1, title="Python Engineer", description="Test", status="active", owner_user_id=42),
        Candidate(candidate_id=1, name="Taylor", resume_path="test"),
        Application(job_id=1, candidate_id=1),
    ])

    def studio(owner, title, model, grade):
        interview = StudioSession(recruiter_id=owner, status="completed", role=title, mode="demo",
                                  candidate_id=1, candidate_name="Taylor", total_questions=1, model=model,
                                  selection_threshold=7.0, rubric_version="v1")
        db.add(interview)
        db.flush()
        db.add(InterviewReport(session_id=interview.session_id, candidate_id=1, snapshot={"final_score": grade}))
        db.commit()

    def score():
        return client.get("/api/analytics?job_id=1").json()["rankings"][0]["interview_score"]

    studio(42, "Python Engineer", "demo", 10)
    studio(52, "Python Engineer", "local:model", 10)
    studio(42, "Data Analyst", "local:model", 10)
    assert score() is None
    studio(42, "python engineer", "local:model", 7.5)
    assert score() == 75
    db.add(Job(job_id=2, title="Python Engineer", description="Duplicate title", status="active", owner_user_id=42))
    db.commit()
    assert score() is None


def test_graduation_level_requires_recognizable_evidence():
    assert _education("B.Tech", "Bachelor")[0] == 100
    assert _education("Master of Arts", "Bachelor")[0] == 100
    assert _education("BSc Physics", "Master")[0] == 0
    assert _education("Unknown", "Bachelor")[0] is None
    assert _education("", "")[0] == 100
