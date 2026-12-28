"""Open the existing local workspace with its saved accounts and Milestone 3."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import NamedTemporaryFile
from typing import BinaryIO
import webbrowser

from scripts.local_services import ROOT, check_ports, local_services, monitor, wait_for
from scripts.setup_free_ai import MODEL


API_PORT, UI_PORT = 8000, 8501
API = f"http://127.0.0.1:{API_PORT}"
WEBSITE = f"http://127.0.0.1:{UI_PORT}"
DB_NAME = "recruitment_copilot.db"


def prepare_database(root: Path) -> None:
    """Never create an empty workspace or replace a previous recovery point."""
    path = root / DB_NAME
    if not path.is_file():
        raise SystemExit(f"Cannot find your original database at {path}. No database was created.")
    backup = root / ".backups" / "before-milestone-3.db"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        if source.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise SystemExit("The original database failed its integrity check. Startup stopped.")
        tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"users", "candidates"} <= tables or not source.execute(
            "SELECT 1 FROM users WHERE length(password_hash) > 0 LIMIT 1"
        ).fetchone():
            raise SystemExit("No saved accounts found. Open Start-My-Project.cmd in the original project folder.")
        if backup.is_file():
            return
        backup.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile(dir=backup.parent, suffix=".db", delete=False) as temp:
            pending = Path(temp.name)
        try:
            with closing(sqlite3.connect(pending)) as target:
                source.backup(target)
                if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise SystemExit("Could not verify the backup. Startup stopped.")
            pending.rename(backup)
            print(f"Verified the first-start database backup at {backup}", flush=True)
        finally:
            pending.unlink(missing_ok=True)


def original_environment(root: Path) -> dict[str, str]:
    # Use an absolute SQLite URI in read/write-existing mode, even when launched
    # from another directory or a terminal with a demo DATABASE_URL.
    return dict(os.environ, DATABASE_URL=f"sqlite:///{(root / DB_NAME).as_uri()}?mode=rw&uri=true",
                UPLOAD_DIR=str(root / "uploads"), API_BASE_URL=API, FRONTEND_BASE_URL=WEBSITE,
                CORS_ORIGINS=f"{WEBSITE},http://localhost:{UI_PORT}", COPILOT_WORKSPACE="original", PYTHONUNBUFFERED="1",
                STUDIO_LOCAL_AI_PORT="0", STUDIO_LOCAL_AI_TOKEN="")


def use_local_ai(root: Path) -> bool:
    from dotenv import dotenv_values
    mode = os.environ.get("STUDIO_MODE") or dotenv_values(root / ".env").get("STUDIO_MODE") or "demo"
    # Respect explicitly configured live workspaces. Only a completed install enables local AI.
    return mode == "demo" and (root / ".local-ai" / MODEL[0]).is_file()


def claim_workspace(handle: BinaryIO) -> bool:
    """An OS lock is automatically released when the launcher window closes."""
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except (PermissionError, BlockingIOError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify startup and exit.")
    parser.add_argument("--no-browser", action="store_true", help="Leave the browser closed.")
    parser.add_argument("--no-local-ai", action="store_true", help="Skip the local AI service for this run.")
    parser.add_argument("--streamlit", action="store_true", help="Start the previous interface for this session.")
    args = parser.parse_args()
    open_browser = not (args.no_browser or args.check)
    (ROOT / ".tmp").mkdir(exist_ok=True)
    with (ROOT / ".tmp" / "original.lock").open("a+b") as lock:
        if not claim_workspace(lock):
            print("Your original project is already starting or running.", flush=True)
            wait_for(API + "/health")
            wait_for(WEBSITE + "/_stcore/health")
            print(f"Open {WEBSITE}")
            if open_browser:
                webbrowser.open(WEBSITE)
            return
        check_ports(API_PORT, UI_PORT)
        prepare_database(ROOT)
        local_ai = not args.no_local_ai and use_local_ai(ROOT)
        next_ui = not args.streamlit and (ROOT / "web" / "out" / "index.html").is_file()
        if not next_ui and not args.streamlit:
            print("Next.js build unavailable. Opening the previous interface. Run Build-Website.cmd to rebuild.")
        print("Starting " + ("Next.js" if next_ui else "Streamlit") + " with the original project database.", flush=True)
        with local_services(original_environment(ROOT), API_PORT, UI_PORT, local_ai=local_ai,
                            next_ui=next_ui) as children:
            print(f"\nYour original project is ready at {WEBSITE}  |  API docs at {API}/docs")
            print("Sign in with your usual role, email and password. Select Interview studio for Milestone 3.")
            print("Keep this window open. Press Ctrl+C here to stop the project.", flush=True)
            if open_browser:
                webbrowser.open(WEBSITE)
            if not args.check:
                monitor(children)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, sqlite3.Error) as error:
        raise SystemExit(f"Unable to open your local project. {error}") from error
