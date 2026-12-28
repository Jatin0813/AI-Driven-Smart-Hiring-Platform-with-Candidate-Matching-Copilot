"""Run the real browser, API, local model and PDF checks on a disposable database."""
import os
import secrets
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.local_services import ROOT, check_ports, local_services


def main() -> int:
    check_ports(8128, 8728)
    ui, api = "http://127.0.0.1:8728", "http://127.0.0.1:8128"
    with TemporaryDirectory() as temp:
        storage = Path(temp)
        invite = secrets.token_urlsafe(24)
        env = dict(os.environ, DATABASE_URL="sqlite:///" + (storage / "isolated.db").as_posix(),
                   UPLOAD_DIR=str(storage / "uploads"), STUDIO_MODE="demo", STUDIO_QUESTION_COUNT="1",
                   STUDIO_LIVE_STAFF_IDS="[]", STUDIO_OPENAI_API_KEY="", MODERATOR_INVITE_CODE=invite,
                   EMAIL_MODE="console", REQUIRE_EMAIL_VERIFICATION="false", APP_ENV="development",
                   FRONTEND_BASE_URL=ui, API_BASE_URL=api, CORS_ORIGINS=ui, LLM_BASE_URL="", LLM_API_KEY="",
                   TRANSCRIPTION_URL="", ATS_WEBHOOK_URL="", COPILOT_WORKSPACE="original")
        with local_services(env, 8128, 8728, next_ui=True, local_ai=True):
            runner = ["node", "node_modules/@playwright/test/cli.js", "test", *sys.argv[1:]]
            return subprocess.run(runner, cwd=ROOT / "web", env=dict(os.environ,
                RC_TEST_UI=ui, RC_TEST_API=api, RC_TEST_INVITE=invite)).returncode


if __name__ == "__main__":
    raise SystemExit(main())
