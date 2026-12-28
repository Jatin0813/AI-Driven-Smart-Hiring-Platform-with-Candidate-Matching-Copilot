"""Exercise the moderator controls against the real API and an isolated SQLite database."""
from pathlib import Path
from urllib.parse import urlsplit

import requests
from streamlit.testing.v1 import AppTest


def test_manage_jobs_in_workspace(client, monkeypatch):
    def account(role):
        result = client.post("/api/auth/register", json={
            "full_name": "Test User", "email": f"ui-{role}@example.test", "password": "example-password-123",
            "role": role, "invite_code": "test-only-invite-code",
        })
        assert result.status_code == 201, result.text
        return result.json()

    company = account("recruiter")
    moderator = account("hr_manager")
    candidate = account("candidate")
    headers = {"Authorization": f"Bearer {company['access_token']}"}
    job = client.post("/api/jobs", headers=headers, json={
        "title": "UI sample role", "company": "Example", "required_skills": ["Python", "SQL"], "description": "A sample position for reviewing software engineering applications.",
    }).json()
    job_id = job["job_id"]

    from docx import Document
    from io import BytesIO

    mod_headers = {"Authorization": f"Bearer {moderator['access_token']}"}
    cand_headers = {"Authorization": f"Bearer {candidate['access_token']}"}
    approval = next(row for row in client.get("/api/approvals", headers=mod_headers).json()
                    if row["entity_id"] == job_id and row["entity_type"] == "job")
    assert client.post(f"/api/approvals/{approval['approval_id']}/review", headers=mod_headers,
                       json={"decision": "approved", "notes": "Ready"}).status_code == 200
    profile_ids = []
    for name in ("Older Profile", "Newer Profile"):
        document = Document()
        document.add_paragraph(name)
        document.add_paragraph("Skills: Python, SQL")
        output = BytesIO()
        document.save(output)
        uploaded = client.post("/api/upload_resume", headers=cand_headers,
                               files={"file": ("sample.docx", output.getvalue())})
        assert uploaded.status_code == 201
        profile_ids.append(uploaded.json()["candidate_id"])
    submitted = client.post("/api/applications", headers=cand_headers,
                            json={"candidate_id": profile_ids[0], "job_id": job_id})
    assert submitted.status_code == 201
    assert [c["candidate_id"] for c in client.get(f"/api/candidates?job_id={job_id}", headers=headers).json()] == profile_ids[:1]
    assert client.post("/api/match_candidates", headers=headers, json={"job_id": job_id}).status_code == 200

    def transport(method, url, **kwargs):
        target = urlsplit(url)
        kwargs.pop("timeout", None)
        raw = client.request(method, target.path + ("?" + target.query if target.query else ""), **kwargs)
        response = requests.Response()
        response.status_code = raw.status_code
        response._content = raw.content
        return response

    monkeypatch.setattr(requests, "request", transport)
    source = str(Path(__file__).resolve().parents[1] / "frontend" / "app.py")
    for account_data in (company, candidate, moderator):
        ui = AppTest.from_file(source, default_timeout=20)
        ui.session_state["current_user"] = account_data["user"]
        ui.session_state["access_token"] = account_data["access_token"]
        ui.run()
        assert not ui.exception, ui.exception
        for page in ui.radio(key="active_page").options:
            ui.radio(key="active_page").set_value(page).run()
            assert not ui.exception, (page, ui.exception)
            assert not ui.error, (page, ui.error)

        if account_data["user"]["role"] == "candidate":
            ui.radio(key="active_page").set_value("Job matches").run()
            picker = next(box for box in ui.selectbox if box.label == "Profile to apply with")
            picker.set_value(profile_ids[1]).run()
            next(button for button in ui.button if button.label == "Apply to this job").click().run()
            assert not ui.exception, ui.exception
            applications = client.get("/api/applications", headers=cand_headers).json()
            assert {row["candidate_id"] for row in applications if row["job_id"] == job_id} == set(profile_ids)

    ui.radio(key="active_page").set_value("Manage jobs").run()
    ui.button(key=f"remove_job_{job_id}").click().run()
    ui.button(key=f"cancel_job_{job_id}").click().run()
    ui.button(key=f"remove_job_{job_id}").click().run()
    ui.button(key=f"confirm_job_{job_id}").click().run()
    assert not ui.exception, ui.exception
    assert any("deleted" in item.value.lower() for item in ui.success)
    assert job_id not in [item["job_id"] for item in client.get("/api/jobs", headers=headers).json()]
