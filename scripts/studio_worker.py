"""Run with python -m scripts.studio_worker [--once]."""
import argparse
from pathlib import Path
import time
from sqlalchemy.exc import OperationalError

from app.main import create_tables
from app.core.database import SessionLocal
from ats.workflow import run_pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--ready-file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    create_tables()
    if args.ready_file:
        args.ready_file.touch(exist_ok=False)
    while True:
        try:
            with SessionLocal() as db:
                run_pending(db)
        except OperationalError:
            if args.once:
                raise
            print("Database unavailable. Retrying the export queue in five seconds.", flush=True)
        if args.once:
            return
        time.sleep(5)


if __name__ == "__main__":
    main()
