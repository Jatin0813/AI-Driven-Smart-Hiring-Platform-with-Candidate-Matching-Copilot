"""Check only fictional demo data. The main application is never started."""
import pytest
from fastapi.testclient import TestClient

from scripts import public_demo


@pytest.fixture(scope="module")
def demo():
    with TestClient(public_demo.app) as client:
        yield client


def test_demo_snapshot_and_config(demo):
    assert demo.get("/health").json() == {"status": "ok"}
    assert demo.get("/runtime-config.json").json() == {"demo": True, "showcase": True, "publicDemo": True}
    snapshot = demo.get("/showcase.json")
    assert snapshot.content == demo.get("/showcase.json").content
    assert len(snapshot.json()["profiles"]) == 12
    assert "microphone=()" in snapshot.headers["permissions-policy"]
    assert snapshot.headers["x-frame-options"] == "DENY"
    if public_demo.WEB.is_dir():
        assert demo.get("/").status_code == 200


@pytest.mark.parametrize("format", ["docx", "pdf"])
def test_demo_real_parser_for_all_fixtures(demo, format):
    for person in demo.get("/showcase.json").json()["profiles"]:
        path = f"/api/demo/resumes/{person['candidate_id']}/{format}"
        parsed = demo.get(path).json()
        for field in ("name", "education", "experience_years"):
            assert parsed[field] == person[field]
        assert parsed["email"].endswith(".example")
        assert parsed["email"] in parsed["source_lines"]
        assert parsed["skills"]
        assert set(parsed) == {"name", "email", "education", "experience_years", "skills", "source_lines"}
        hits = public_demo._parse.cache_info().hits
        assert demo.get(path).json() == parsed
        assert public_demo._parse.cache_info().hits == hits + 1


def test_demo_denies_mutations_and_privileged_routes(demo):
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in ("/api/auth/signup", "/api/upload_resume", "/api/demo/resumes/1/pdf"):
            assert demo.request(method, path, content=b"blocked").status_code == 405
    assert demo.request("GET", "/api/demo/resumes/1/pdf", content=b"blocked").status_code == 400
    for path in ("/api/auth/me", "/api/candidates", "/openapi.json", "/docs", "/.env"):
        assert demo.get(path).status_code == 404
    for invalid in ("0/pdf", "-1/docx", "13/pdf", "01/docx", "1/doc", "abc/pdf"):
        assert demo.get("/api/demo/resumes/" + invalid).status_code == 404
