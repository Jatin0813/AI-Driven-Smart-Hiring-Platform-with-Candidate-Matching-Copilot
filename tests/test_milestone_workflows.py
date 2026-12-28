"""End-to-end workflow checks with synthetic accounts and resume content."""

from io import BytesIO

from docx import Document


def _register(client, role: str, email: str, invite_code: str = "") -> dict:
    response = client.post("/api/auth/register", json={
        "full_name": f"Demo {role}", "email": email, "password": "Demo-Password-123",
        "role": role, "organization": "Demo Institute", "invite_code": invite_code,
    })
    assert response.status_code == 201, response.text
    return response.json()


def _auth(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


def test_accounts_resume_match_review_interview_screen_and_mock_ats(client):
    candidate_session = _register(client, "candidate", "candidate@example.test")
    candidate_auth = _auth(candidate_session)
    assert candidate_session["user"]["role"] == "candidate"
    assert client.get("/api/auth/me", headers=candidate_auth).status_code == 200
    assert client.post("/api/jobs", headers=candidate_auth, json={}).status_code == 403

    document = Document()
    document.add_paragraph("Demo Candidate")
    document.add_paragraph("candidate@example.test")
    document.add_paragraph("Phone: +1 555 0100")
    document.add_paragraph("Education: Bachelor of Computer Science")
    document.add_paragraph("Experience: 3 years building software applications")
    document.add_paragraph("Skills: Python, SQL, Docker, communication")
    memory_file = BytesIO()
    document.save(memory_file)
    upload = client.post("/api/upload_resume", headers=candidate_auth,
                         files={"file": ("synthetic_resume.docx", memory_file.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert upload.status_code == 201, upload.text
    candidate = upload.json()
    assert candidate["candidate_id"] > 0
    assert set(candidate["skills"]) >= {"Python", "SQL"}
    assert client.get("/api/candidates", headers=candidate_auth).json()[0]["candidate_id"] == candidate["candidate_id"]

    recruiter_session = _register(client, "recruiter", "company@example.test")
    recruiter_auth = _auth(recruiter_session)
    job_response = client.post("/api/jobs", headers=recruiter_auth, json={
        "title": "Junior Software Engineer", "company": "Demo Institute", "location": "Remote",
        "description": "Build and support software applications with Python and SQL for our product team.",
        "required_skills": ["Python", "SQL"], "preferred_skills": ["Docker"], "min_experience": 2,
    })
    assert job_response.status_code == 201, job_response.text
    job = job_response.json()
    assert job["status"] == "pending_review"

    reviewer_session = _register(client, "hr_manager", "reviewer@example.test", "test-only-invite-code")
    reviewer_auth = _auth(reviewer_session)
    approvals = client.get("/api/approvals", headers=reviewer_auth).json()
    approval = next(item for item in approvals if item["entity_id"] == job["job_id"])
    decision = client.post(f"/api/approvals/{approval['approval_id']}/review", headers=reviewer_auth,
                           json={"decision": "approved", "notes": "Synthetic test approval."})
    assert decision.status_code == 200, decision.text
    assert any(item["job_id"] == job["job_id"] for item in client.get("/api/jobs", headers=candidate_auth).json())

    assert client.get("/api/candidates", headers=recruiter_auth).json() == []
    submitted = client.post("/api/applications", headers=candidate_auth,
                            json={"candidate_id": candidate["candidate_id"], "job_id": job["job_id"]})
    assert submitted.status_code == 201, submitted.text
    other = _auth(_register(client, "recruiter", "separate@example.test"))
    assert client.get("/api/candidates", headers=other).json() == []
    assert client.delete(f"/api/jobs/{job['job_id']}", headers=other).status_code == 403
    match_response = client.post("/api/match_candidates", headers=recruiter_auth, json={"job_id": job["job_id"]})
    assert match_response.status_code == 200, match_response.text
    match = match_response.json()[0]
    assert match["score"] > 0
    assert match["matched_skills"]
    assert match["human_review_required"] is True
    stage = client.patch(f"/api/matches/{match['match_id']}/stage", headers=recruiter_auth, json={"stage": "screened"})
    assert stage.status_code == 200, stage.text
    assert client.get("/api/dashboard", headers=recruiter_auth).json()["pipeline"]["Applied"] == 1
    reviewed = client.patch(f"/api/applications/{submitted.json()['application_id']}", headers=recruiter_auth,
                            json={"status": "screened"})
    assert reviewed.status_code == 200
    assert client.get("/api/dashboard", headers=recruiter_auth).json()["pipeline"]["Screened"] == 1
    gap = client.get("/api/skill_gap", headers=candidate_auth, params={"job_id": job["job_id"], "candidate_id": candidate["candidate_id"]})
    assert gap.status_code == 200, gap.text

    questions_response = client.post("/api/interview_questions", headers=candidate_auth,
                                    json={"job_id": job["job_id"], "count": 3})
    assert questions_response.status_code == 201, questions_response.text
    question = questions_response.json()[0]
    answer = client.post("/api/interview_simulation", headers=candidate_auth,
                         json={"question_id": question["question_id"], "answer": "I would test a small example and explain the trade-offs."})
    assert answer.status_code == 201, answer.text
    assert answer.json()["human_review_required"] is True
    answer_review = client.post(f"/api/interview/results/{answer.json()['result_id']}/review", headers=reviewer_auth,
                                json={"score": 4, "feedback": "Synthetic interview note."})
    assert answer_review.status_code == 200, answer_review.text
    session_detail = client.get(f"/api/interview/sessions/{answer.json()['session_id']}", headers=candidate_auth)
    assert session_detail.status_code == 200, session_detail.text
    assert session_detail.json()["answers"][0]["reviewer_score"] == 4

    screening_response = client.post("/api/screening", headers=recruiter_auth,
                                     data={"candidate_id": str(candidate["candidate_id"]), "job_id": str(job["job_id"]), "transcript": "Synthetic screening transcript."},
                                     files={"file": ("screening.wav", b"synthetic audio bytes", "audio/wav")})
    assert screening_response.status_code == 201, screening_response.text
    screening_id = screening_response.json()["screening_id"]
    human_review = client.post(f"/api/screening/{screening_id}/review", headers=reviewer_auth,
                               json={"score": 4, "feedback": "Synthetic reviewer note."})
    assert human_review.status_code == 200, human_review.text

    denied_sync = client.post("/api/ats/sync", headers=recruiter_auth,
                              json={"candidate_id": candidate["candidate_id"], "job_id": job["job_id"]})
    assert denied_sync.status_code == 409
    candidate_review = client.post(f"/api/candidates/{candidate['candidate_id']}/review", headers=reviewer_auth,
                                   json={"decision": "approved", "notes": "Synthetic profile review."})
    assert candidate_review.status_code == 200, candidate_review.text
    synced = client.post("/api/ats/sync", headers=recruiter_auth,
                         json={"candidate_id": candidate["candidate_id"], "job_id": job["job_id"]})
    assert synced.status_code == 201, synced.text
    assert synced.json()["status"] == "synced_to_local_mock"

    report = client.get("/api/reports/candidates.csv", headers=recruiter_auth, params={"job_id": job["job_id"]})
    assert report.status_code == 200
    assert "Candidate,Email" in report.text
    deletion = client.delete(f"/api/jobs/{job['job_id']}", headers=reviewer_auth)
    assert deletion.status_code == 200, deletion.text
    assert all(row["job_id"] != job["job_id"] for row in client.get("/api/jobs", headers=candidate_auth).json())
    assert client.get("/api/applications", headers=candidate_auth).json() == []
    assert client.get("/api/matches", headers=candidate_auth).json() == []
    assert client.get("/api/ats/events", headers=recruiter_auth).json() == []
    assert client.get("/api/interview/sessions", headers=candidate_auth).json()[0]["job_id"] is None
    assert client.get("/api/screening", headers=candidate_auth).json()[0]["job_id"] is None
    assert client.get("/api/candidates", headers=candidate_auth).json()[0]["candidate_id"] == candidate["candidate_id"]
    assert client.post("/api/auth/logout", headers=candidate_auth).status_code == 200
    assert client.get("/api/auth/me", headers=candidate_auth).status_code == 401
