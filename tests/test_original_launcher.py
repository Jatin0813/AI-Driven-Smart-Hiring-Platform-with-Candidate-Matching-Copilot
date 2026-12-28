"""Launcher safety checks use only temporary, synthetic SQLite files."""
from contextlib import closing
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from scripts.run_original import DB_NAME, claim_workspace, original_environment, prepare_database


def test_only_installed_original_enables_local_ai(monkeypatch, tmp_path):
    from scripts.run_original import use_local_ai
    from scripts.setup_free_ai import MODEL
    monkeypatch.delenv("STUDIO_MODE", raising=False)
    assert not use_local_ai(tmp_path)
    (tmp_path / ".local-ai").mkdir()
    (tmp_path / ".local-ai" / MODEL[0]).touch()
    assert use_local_ai(tmp_path)
    (tmp_path / ".env").write_text("STUDIO_MODE=live\n")
    assert not use_local_ai(tmp_path)


def test_missing_or_empty_database_cannot_start(tmp_path):
    path = tmp_path / DB_NAME
    with pytest.raises(SystemExit, match="original database"):
        prepare_database(tmp_path)
    assert not path.exists()
    with closing(sqlite3.connect(path)) as db:
        db.executescript("CREATE TABLE candidates(id INTEGER); CREATE TABLE users(password_hash TEXT);")
    with pytest.raises(SystemExit, match="No saved accounts"):
        prepare_database(tmp_path)
    assert not (tmp_path / ".backups").exists()


def test_backup_precedes_updates_and_is_not_overwritten(tmp_path):
    with closing(sqlite3.connect(tmp_path / DB_NAME)) as db:
        db.executescript("""
            CREATE TABLE candidates(id INTEGER);
            INSERT INTO candidates VALUES (5);
            CREATE TABLE users(password_hash TEXT);
            INSERT INTO users VALUES ('synthetic-hash');
        """)
        prepare_database(tmp_path)
        db.executescript("INSERT INTO candidates VALUES (6);")
        prepare_database(tmp_path)
        assert db.execute("SELECT count(*) FROM candidates").fetchone() == (2,)
    backup = tmp_path / ".backups" / "before-milestone-3.db"
    with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as original:
        assert original.execute("SELECT * FROM candidates").fetchall() == [(5,)]
        assert original.execute("SELECT * FROM users").fetchall() == [("synthetic-hash",)]


def test_environment_is_pinned_to_original_even_from_another_directory(monkeypatch, tmp_path):
    project = tmp_path / "my project"
    project.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///.demo/interview-studio.db")
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:8013")
    monkeypatch.setenv("COPILOT_WORKSPACE", "demo")
    env = original_environment(project)
    assert env["COPILOT_WORKSPACE"] == "original"
    assert env["API_BASE_URL"] == "http://127.0.0.1:8000"
    assert env["UPLOAD_DIR"] == str(project / "uploads")
    engine = create_engine(env["DATABASE_URL"])
    try:
        with pytest.raises(OperationalError):
            engine.connect()
        assert not (project / DB_NAME).exists()
        with closing(sqlite3.connect(project / DB_NAME)) as db:
            db.executescript("CREATE TABLE candidates(id INTEGER); INSERT INTO candidates VALUES (42);")
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT id FROM candidates").scalar() == 42
    finally:
        engine.dispose()


def test_second_click_uses_running_launcher_and_lock_releases(tmp_path):
    path = tmp_path / "original.lock"
    with path.open("a+b") as first, path.open("a+b") as second:
        assert claim_workspace(first)
        assert not claim_workspace(second)
    with path.open("a+b") as subsequent:
        assert claim_workspace(subsequent)
