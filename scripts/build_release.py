"""Build the portable source release without personal records or installed environments."""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
NAME = "RecruitmentCopilot_Milestone4"
FILES = (
    ".dockerignore", ".gitignore", ".env.example", ".env.milestone3.example",
    ".env.mysql.example", ".env.sqlite.example", ".env.production.example",
    ".github/workflows/tests.yml", ".streamlit/config.toml", "Dockerfile.api",
    "Dockerfile.frontend", "Dockerfile.demo", "requirements-demo.txt", "README.md", "MILESTONE_3_CHECKLIST.md", "Start-Demo.cmd", "Start-My-Project.cmd",
    "Setup-Free-AI.cmd", "Build-Website.cmd", "Start-Classic.cmd", "Start-Next-Demo.cmd",
    "web/package.json", "web/package-lock.json", "web/tsconfig.json", "web/next.config.mjs",
    "web/postcss.config.mjs", "web/playwright.config.ts", "web/api.ts", "web/app/icon.svg",
    "alembic.ini", "migrations/script.py.mako", "db/schema.sql", "ats/README.md", "app/data/skills.csv",
    "ats/.env.example", "data/evaluation/README.md", "database/create_mysql_database.sql",
    "docker-compose.yml", "docker-compose.milestone3.yml", "docker-compose.production.yml",
    "requirements.txt", "requirements-windows.lock", "requirements-dev.txt", "requirements-nlp.txt",
    "docs/MILESTONE_3_DEMO.md", "docs/Sample_Interview_Report.pdf", "docs/meeting_demo_script.md",
    "docs/milestone1_process.md", "docs/mysql_meeting_setup.md",
    "docs/LOCAL_SETUP.md", "docs/MILESTONE_4.md", "docs/benchmark-m4.json",
)


def release_files():
    """Include the website sources and public export, never installed dependencies or personal files."""
    sources = (ROOT / item for item in ("app", "ats", "db", "frontend", "interview", "migrations", "scripts", "tests"))
    files = [ROOT / name for name in FILES]
    files.extend(file for source in sources for file in source.rglob("*.py") if "__pycache__" not in file.parts)
    web = ROOT / "web"
    for pattern in ("*.tsx", "sample.ts", "*.css", "app/*.tsx", "app/*.css", "e2e/*.ts"):
        files.extend(web.glob(pattern))
    public = web / "out"
    if not (public / "index.html").is_file() or not list((public / "_next" / "static").rglob("*.js")):
        raise RuntimeError("Build the Next.js website before packaging it.")
    for item in public.rglob("*"):
        if item.is_file():
            if item.suffix.lower() not in {".js", ".css", ".svg", ".woff2", ".html", ".txt"}:
                raise RuntimeError(f"Unexpected file in the public website: {item.name}")
            files.append(item)
    return sorted(files)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / (NAME + ".zip"))
    target = parser.parse_args().output
    target.parent.mkdir(parents=True, exist_ok=True)
    files = release_files()
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file in files:
            if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(ROOT):
                raise RuntimeError(f"Missing or unsafe input: {file}")
            if file.suffix == ".py":
                compile(file.read_bytes(), str(file), "exec")
            archive.write(file, (Path(NAME) / file.relative_to(ROOT)).as_posix())
    with ZipFile(target) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(files):
            raise RuntimeError("Release validation failed.")
    print(f"Compiled Python sources and verified {len(files)} files in {target}")


if __name__ == "__main__":
    main()
