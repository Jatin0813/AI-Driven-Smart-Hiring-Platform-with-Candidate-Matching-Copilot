"""Run the suite against a temporary synthetic SQLite database, never the demo DB."""

import os
import shutil
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_ROOT = Path(__file__).resolve().parents[1] / ".tmp" / f"pytest-{uuid.uuid4().hex}"
TEST_ROOT.mkdir(parents=True, exist_ok=True)
test_postgres = os.getenv("STUDIO_TEST_DATABASE_URL")
if test_postgres:
    from sqlalchemy.engine import make_url
    test_url = make_url(test_postgres)
    if test_url.get_backend_name() != "postgresql" or test_url.database != "studiotests" or test_url.host not in {"localhost", "127.0.0.1"}:
        raise RuntimeError("Integration tests require a dedicated local PostgreSQL database named studiotests.")
os.environ["DATABASE_URL"] = test_postgres or f"sqlite:///{(TEST_ROOT / 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(TEST_ROOT / "uploads")
os.environ["MODERATOR_INVITE_CODE"] = "test-only-invite-code"
os.environ["STUDIO_MODE"] = "demo"
os.environ["STUDIO_LOCAL_AI_PORT"] = "0"
os.environ["STUDIO_LOCAL_AI_TOKEN"] = ""
os.environ["STUDIO_QUESTION_COUNT"] = "5"
os.environ["STUDIO_SELECTION_THRESHOLD"] = "7.0"
os.environ["APP_ENV"] = "development"
os.environ["EMAIL_MODE"] = "console"
os.environ["REQUIRE_EMAIL_VERIFICATION"] = "false"
os.environ["ATS_WEBHOOK_URL"] = ""
os.environ["TRANSCRIPTION_URL"] = ""
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_API_KEY"] = ""

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_database():
    yield
    from app.core.database import engine
    engine.dispose()
    shutil.rmtree(TEST_ROOT, ignore_errors=True)
