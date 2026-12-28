"""Verify the full migration chain independently of the runtime create_all path."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path


def test_fresh_sqlite_upgrade(tmp_path):
    database = tmp_path / "fresh.db"
    # Alembic reads cached application settings at import time. Isolate it in a child.
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "DATABASE_URL": f"sqlite:///{database.as_posix()}"},
        check=True,
    )
    with closing(sqlite3.connect(database)) as db:
        keys = {(row[3], row[2], row[4], row[6]) for row in db.execute("PRAGMA foreign_key_list(candidates)")}
        for name in ("owner_user_id", "reviewed_by"):
            assert (name, "users", "user_id", "SET NULL") in keys
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        db.execute("SELECT source FROM applications LIMIT 0")
        db.execute("SELECT education_requirement FROM jobs LIMIT 0")
