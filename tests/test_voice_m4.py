"""M4 privacy, consent, upload and separate AI / moderator feedback checks."""
import io
import wave
from uuid import uuid4

from docx import Document
from pydantic import SecretStr

from app.services import voice


def _account(client, role="candidate"):
    session = client.post("/api/auth/register", json={
        "role": role, "full_name": "Avery Test", "email": uuid4().hex + "@example.test",
        "organization": "Example", "password": "Voice-test-123!",
        "invite_code": "test-only-invite-code" if role == "hr_manager" else "",
    })
    assert session.status_code == 201
    return {"Authorization": "Bearer " + session.json()["access_token"]}


def _profile(client, auth):
    doc = Document()
    doc.add_paragraph("Avery Test")
    doc.add_paragraph("avery@example.test")
    doc.add_paragraph("Skills: Python, SQL")
    data = io.BytesIO()
    doc.save(data)
    upload = client.post("/api/upload_resume", headers=auth, files={"file": (
        "answer.docx", data.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert upload.status_code == 201
    return upload.json()["candidate_id"]


def _wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        audio.writeframes(bytes(1600))
    return buf.getvalue()


def test_voice_consent_and_roles(client, monkeypatch):
    user, other = _account(client), _account(client)
    moderator, recruiter = _account(client, "hr_manager"), _account(client, "recruiter")
    args = {"candidate_id": _profile(client, user), "question": "What did you test?",
            "transcript": "I tested a SQL query against the expected results."}
    files = {"file": ("answer.wav", _wav(), "audio/wav")}
    path = "/api/voice/answers"
    assert client.post(path, headers=user, data=args).status_code == 400
    args["consent"] = "true"
    assert client.post(path, headers=other, data=args).status_code == 403
    assert client.post(path, headers=recruiter, data=args).status_code == 403
    assert client.post(path, headers=user, data=args, files={
        "file": ("answer.wav", b"wrong audio container", "audio/wav")}).status_code == 415
    assert client.post(path, headers=user, data={**args, "confidence": 6}).status_code == 422

    preview = "/api/voice/transcribe"
    provider_calls = []
    monkeypatch.setattr(voice.settings, "transcription_url", "https://example.invalid")
    monkeypatch.setattr(voice, "transcribe_audio", lambda content, name: provider_calls.append(name) or "Draft")
    assert client.post(preview, headers=user, data={
        "candidate_id": args["candidate_id"]}, files=files).status_code == 400
    assert client.post(preview, headers=other, data=args, files=files).status_code == 403
    assert not provider_calls
    assert client.post(preview, headers=user, data=args, files=files).json() == {"transcript": "Draft"}
    assert provider_calls == ["answer.wav"]
    assert client.get("/api/screening", headers=user).json() == []

    created = client.post(path, headers=user, data=args)
    assert created.status_code == 201
    no_ai = created.json()["screening_id"]
    assert client.post(f"/api/voice/{no_ai}/evaluate", headers=user).status_code == 403

    args.update(confidence=4, allow_local_ai=True, source="provider")
    created = client.post(path, headers=user, data=args, files=files)
    assert created.status_code == 201
    ident = created.json()["screening_id"]
    audio_url = f"/api/voice/{ident}/audio"
    assert client.get(audio_url, headers=user).content == _wav()
    assert client.get(audio_url, headers=other).status_code == 404
    assert client.get(f"/api/screening/{ident}/audio", headers=recruiter).status_code == 403
    assert client.get(f"/api/screening/{ident}/audio", headers=moderator).content == _wav()

    check = f"/api/voice/{ident}/evaluate"
    assert client.post(check, headers=other).status_code == 404
    assert client.post(check, headers=user).status_code == 503
    monkeypatch.setattr(voice.studio, "local_ai_port", 9999)
    monkeypatch.setattr(voice.studio, "local_ai_token", SecretStr("test-only"))
    calls = []

    def generate(model, instruction, data, schema, **kwargs):
        calls.append(data)
        return {"technical": 70, "communication": 90, "evidence": 80,
                "feedback": "Add a specific test result.", "quote": "unsupported quote"}
    monkeypatch.setattr(voice, "complete", generate)
    scored = client.post(check, headers=user)
    assert scored.status_code == 200
    assert scored.json()["overall"] == 80 and scored.json()["quote"] == ""
    assert client.post(check, headers=user).json() == scored.json()
    assert calls == [{"role": "General interview", "question": args["question"], "answer": args["transcript"]}]
    reviewed = client.post(f"/api/screening/{ident}/review", headers=moderator,
                           json={"score": 4, "feedback": "Good example."})
    assert reviewed.status_code == 200
    assessment = reviewed.json()["assessment"]
    assert assessment["evaluation"] == scored.json()
    assert assessment["human_score"] == 4 and not assessment["human_review_required"]
    assert assessment["self_reported_confidence"] == 4
    assert client.get("/api/screening", headers=other).json() == []
