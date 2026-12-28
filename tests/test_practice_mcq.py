"""Check grading and account isolation with disposable local fixtures only."""

from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from docx import Document

from app.services.practice_bank import BANK
from app.services.practice_mcq import PREFIX, grade_choice, suggest_mcqs


def test_practice_choices_are_distinct_with_one_answer_and_feedback():
    assert sum(not entry[0] for entry in BANK.values()) >= 10
    assert len({entry[1] for entry in BANK.values()}) == len(BANK)
    for key, (_, prompt, correct, distractors, why) in BANK.items():
        assert len(PREFIX + key) <= 80 and prompt and why
        assert len({correct, *distractors}) == 4
        for option in [correct, *distractors]:
            assert option and option.strip() == option
            assert grade_choice(PREFIX + key, option) == {
                "is_correct": option == correct, "correct_answer": correct, "explanation": why,
            }
    profile = SimpleNamespace(profile_json={"skills": ["Python"]})
    role = SimpleNamespace(title="SQL developer", required_skills=["SQL"])
    assert all("python" in BANK[q["category"][len(PREFIX):]][0] for q in suggest_mcqs(None, profile, 3))
    assert all("sql" in BANK[q["category"][len(PREFIX):]][0] for q in suggest_mcqs(role, profile, 3))
    assert len({q["question"] for q in suggest_mcqs(None, None, 10)}) == 10


def test_quiz_feedback_is_saved_separately_from_written_and_human_scores(client):
    def account():
        email = uuid4().hex + "@example.test"
        r = client.post("/api/auth/register", json={"email": email, "password": "Practice-2026!",
                        "full_name": "Jamie Carter", "role": "candidate"})
        assert r.status_code == 201
        return {"Authorization": "Bearer " + r.json()["access_token"]}

    me, other = account(), account()
    doc = Document()
    doc.add_paragraph("Jamie Carter")
    doc.add_paragraph("jamie@example.test")
    doc.add_paragraph("Skills: Python, SQL")
    data = BytesIO()
    doc.save(data)
    profile = client.post("/api/upload_resume", headers=me, files={"file": (
        "practice.docx", data.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert profile.status_code == 201
    generate, submit, history = "/api/interview_questions", "/api/interview_simulation", "/api/interview/sessions"
    request = {"candidate_id": profile.json()["candidate_id"], "count": 3, "question_type": "mcq"}
    assert client.post(generate, headers=other, json=request).status_code == 403
    assert client.post(generate, headers=me, json={**request, "use_external_llm": True}).status_code == 400
    assert client.post(generate, headers=me, json={**request, "question_type": "unknown"}).status_code == 422
    created = client.post(generate, headers=me, json=request)
    assert created.status_code == 201
    quiz = created.json()
    assert len(quiz) == 3
    session = None
    for index, q in enumerate(quiz):
        assert q["question_type"] == "mcq" and q["source"] == "local_mcq"
        assert not set(q) & {"is_correct", "correct_answer", "explanation"}
        _, _, correct, wrong, why = next(row for row in BANK.values() if row[1] == q["question"])
        assert set(q["options"]) == {correct, *wrong}
        body = {"session_id": session, "question_id": q["question_id"], "answer": wrong[0] if index == 1 else correct}
        assert client.post(submit, headers=other, json=body).status_code == 403
        assert client.post(submit, headers=me, json={**body, "answer": "unknown choice"}).status_code == 422
        r = client.post(submit, headers=me, json=body)
        assert r.status_code == 201
        result = r.json()
        assert result["is_correct"] == (index != 1)
        assert result["correct_answer"] == correct and result["explanation"] == why
        assert result["human_review_required"] is False
        assert client.post(submit, headers=me, json=body).json()["result_id"] == result["result_id"]
        assert client.post(submit, headers=me, json={**body, "answer": wrong[1]}).status_code == 409
        session = result["session_id"]
    summary, = client.get(history, headers=me).json()
    assert summary["answer_count"] == 3 and summary["correct_count"] == 2
    assert client.get(f"{history}/{session}", headers=other).status_code == 403
    answers = client.get(f"{history}/{session}", headers=me).json()["answers"]
    assert [a["is_correct"] for a in answers] == [True, False, True]
    assert all(a["reviewer_score"] is None and a["explanation"] for a in answers)
    written = client.post(generate, headers=me, json={"count": 1}).json()[0]
    response = {"question_id": written["question_id"], "answer": "I used a checklist."}
    assert client.post(submit, headers=me, json={**response, "session_id": session}).status_code == 409
    assert client.post(submit, headers=me, json=response).json()["human_review_required"]
