"""Reproducible synthetic checks. Run with python -m scripts.benchmark_m4 [--output report.json]."""

import argparse
from collections import Counter
from contextlib import chdir
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


# Hand-authored labels. They are not extracted from the application's ontology or predictions.
PROFILES = [
    ("Alex Rao", "B.Tech", 3, "Python, SQL, Docker"),
    ("Priya Das", "MBA", 4, "Excel, Power BI, Tableau"),
    ("Jose Silva", "BSc", 2, "React, TypeScript, CSS"),
    ("Tara Ali", "MCA", 5, "Java, Kotlin, Git"),
    ("Robin O'Neill", "Diploma", 1, "HTML, CSS, JavaScript"),
    ("Mei Chen", "PhD", 6, "Python, Machine Learning, PyTorch"),
    ("Isha Patel", "BCA", 2, "PostgreSQL, SQL, Redis"),
    ("Amara White", "MSc", 3, "Pandas, NumPy, Data Analysis"),
    ("Leon Garcia", "BTech", 4, "Go, Docker, Kubernetes"),
    ("Sam Lee", "M.Tech", 2, "C++, MATLAB, Git"),
    ("Noor Khan", "Bachelor", 7, "PHP, Laravel, MySQL"),
    ("Yusuf Malik", "B.Sc", 2, "Figma, HTML, CSS"),
    ("Jo Park", "Master", 6, "Linux, Bash, AWS"),
    ("Kim van Ross", "MCA", 4, "MongoDB, Node.js, Express.js"),
    ("Anita Nair", "BE", 1, "Excel, SQL, Python"),
    ("Taylor Anand", "MSc", 3, "Scala, Apache Spark, Hadoop"),
]

# Four pre-labelled examples per vacancy. A positive means the reviewer would
# consider the profile for discussion. Examples include transferable skills,
# missing core skills and insufficient experience. Never used to train the matcher.
# (role, requirements, years, (label, years, skills) ...)
MATCH_CASES = [
    ("Backend developer", "Python,SQL,FastAPI", 2, [
        (True, 2, "Python,SQL,Fast API"), (True, 4, "Python,SQL,Django"),
        (False, 1, "Python,Java"), (False, 4, "JavaScript,CSS,HTML")]),
    ("Frontend developer", "React,TypeScript,CSS", 2, [
        (True, 3, "ReactJS,TS,CSS,HTML"), (True, 2, "React,TypeScript,CSS"),
        (False, 1, "HTML,CSS"), (False, 4, "Angular,TypeScript,CSS")]),
    ("Data analyst", "Excel,SQL,Tableau", 2, [
        (True, 2, "SQL,Excel,Tableau,Power BI"), (True, 4, "Excel,SQL,Power BI"),
        (False, 1, "SQL,Python"), (False, 5, "Java,Go")]),
    ("Cloud engineer", "Docker,Kubernetes,AWS", 4, [
        (True, 5, "Docker,Kubernetes,AWS,Linux,Bash"), (True, 4, "AWS,Kubernetes,Docker"),
        (False, 1, "Kubernetes,Docker,AWS"), (False, 6, "AWS,Excel")]),
    ("Mobile developer", "Kotlin,Java,Git", 2, [
        (True, 3, "Java,Git,Kotlin"), (True, 2, "Kotlin,Git,Java,SQL"),
        (False, 1, "Java,Git"), (False, 5, "Swift,Git")]),
    ("Data engineer", "Scala,Apache Spark,SQL", 3, [
        (True, 3, "Spark,Scala,SQL"), (True, 6, "SQL,Scala,Spark,Hadoop"),
        (False, 2, "Python,SQL"), (False, 7, "Excel,SQL,Tableau")]),
    ("Machine learning engineer", "Python,Machine Learning,PyTorch", 3, [
        (True, 5, "Python,ML,PyTorch"), (True, 3, "Python,Machine Learning,PyTorch,Pandas"),
        (False, 4, "Python,SQL"), (False, 1, "Machine Learning,Python")]),
    ("Database engineer", "PostgreSQL,SQL,Redis", 4, [
        (True, 5, "Postgres,SQL,Redis"), (True, 4, "PostgreSQL,SQL,Redis,Linux"),
        (False, 5, "MySQL,SQL"), (False, 1, "Postgres,Redis")]),
]
MATCH_THRESHOLD = 70
STAGES = ["applied", "screened", "interview", "offered", "hired", "rejected", "withdrawn"]
N_APPLICATIONS = 200


def fixture(index, row):
    """Create one selectable-text PDF or DOCX and its expected field values."""
    from docx import Document
    import pymupdf

    name, degree, years, skills = row
    email = f"fixture{index:02d}@example.test"
    phone = ("+1 202 555 01", "202-555-01", "+1.202.555.01", "20255501")[index % 4] + f"{index:02d}"
    project = ("Expense tracker", "Volunteer calendar", "Product inventory", "Order reporting")[index % 4]
    education = f"{degree}, Example College"
    labels = [("Education", "Experience", "Skills", "Projects"),
              ("Qualifications", "Employment", "Technical Skills", "Selected Projects"),
              ("Academic Background", "Work History", "Core Competencies", "Personal Projects")]
    duration = ("years", "yrs", "years of experience")[index % 3]
    fields = [education, f"{years} {duration} supporting a product team", skills, project]
    sections = list(zip(labels[index % 3], fields))
    if index % 4 >= 2:
        sections.reverse()
    if index in (3, 12):  # compact inline labels
        lines = [f"{k}: {v}" for k, v in sections]
    else:
        lines = [part for k, v in sections for part in [k.upper() if index % 2 else k + ":", v]]
    contact = [name, email, phone] if index % 3 else [name, f"{email} | {phone}"]
    expected = dict(name=name, email=email, phone=phone, education=education, experience_years=years,
                    skills=skills.split(", "), projects=[project])
    if index % 2:
        doc = Document()
        doc.add_heading(contact[0], level=1)
        if index % 4 == 1:
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text, table.cell(0, 1).text = email, phone
        else:
            for line in contact[1:]:
                doc.add_paragraph(line)
        for line in lines:
            doc.add_paragraph(line)
        buf = BytesIO()
        doc.save(buf)
        return expected, "docx", buf.getvalue()
    with pymupdf.open() as doc:
        page = doc.new_page()
        for pos, line in enumerate(contact + lines):
            page.insert_text((48, 60 + 22 * pos), line, fontsize=11 if pos else 15)
        return expected, "pdf", doc.tobytes()


def field_value(field, value):
    if field == "phone":
        return re.sub(r"\D", "", str(value or ""))
    if isinstance(value, list):
        return sorted(field_value("", v) for v in value)
    return " ".join(str(value).casefold().split())


def parsing(client, headers):
    passed, checks, by_format, failures = Counter(), Counter(), Counter(), []
    for i, row in enumerate(PROFILES):
        expected, fmt, content = fixture(i, row)
        by_format[fmt] += 1
        result = client.post("/api/upload_resume", headers=headers,
                             files={"file": (f"fixture_{i}.{fmt}", content)})
        actual = result.json() if result.status_code == 201 else {}
        for field, target in expected.items():
            checks[field] += 1
            if field_value(field, actual.get(field)) == field_value(field, target):
                passed[field] += 1
            else:
                failures.append({"fixture": i, "format": fmt, "field": field, "http": result.status_code})
    correct, total = sum(passed.values()), sum(checks.values())
    return {"documents": dict(by_format), "fields_checked": total, "correct": correct,
            "accuracy_pct": round(100 * correct / total, 2), "target_pct": 90,
            "meets_target": 100 * correct >= 90 * total,
            "method": "Exact normalized field values, phone digits and order-independent skill/project lists. "
                      "Every field on a failed upload counts as a miss.",
            "per_field_correct": {field: passed[field] for field in checks}, "misses": failures}


def matching():
    from app.models import Candidate, Job
    from app.services.matching import compare_candidate

    counts = Counter(dict(tp=0, tn=0, fp=0, fn=0))
    misses = []
    for title, requirements, minimum, examples in MATCH_CASES:
        job = Job(title=title, description=title, required_skills=requirements.split(","),
                  preferred_skills=[], min_experience=minimum)
        for i, (expected, years, skills) in enumerate(examples):
            candidate = Candidate(education="Bachelor of Science", experience_years=years,
                                  profile_json={"skills": skills.split(",")})
            score = compare_candidate(candidate, job)["score"]
            predicted = score >= MATCH_THRESHOLD
            counts[("t" if predicted == expected else "f") + ("p" if predicted else "n")] += 1
            if predicted != expected:
                misses.append({"role": title, "case": i, "expected": expected, "score": score})
    total = sum(counts.values())
    correct = counts["tp"] + counts["tn"]
    return {"vacancies": len(MATCH_CASES), "pairs": total, "threshold": MATCH_THRESHOLD,
            "method": "Compare the existing job matcher score >= threshold to fixed binary review labels. "
                      "Uses structured profiles, independent of resume extraction and interview ranking.",
            "accuracy_pct": round(100 * correct / total, 2), "target_pct": 85,
            "meets_target": 100 * correct >= 85 * total, "confusion": dict(counts), "misses": misses}


def seed(recruiter, outsider):
    from app.core.database import SessionLocal
    from app.models import Application, Candidate, Job

    with SessionLocal() as db:
        openings = [Job(owner_user_id=recruiter, title=title, description=title, company="Example",
                        required_skills=required.split(","), min_experience=years, status="active",
                        education_requirement="Bachelor") for title, required, years, _ in MATCH_CASES]
        openings.append(Job(owner_user_id=outsider, title="Private", description="Private", status="active"))
        db.add_all(openings)
        people = [Candidate(name=f"Profile {i}", resume_path="", education="Bachelor of Science",
                            experience_years=i % 8, skills=PROFILES[i % len(PROFILES)][3])
                  for i in range(N_APPLICATIONS + 10)]
        db.add_all(people)
        db.flush()
        for i, person in enumerate(people):
            job = openings[i % len(MATCH_CASES)] if i < N_APPLICATIONS else openings[-1]
            db.add(Application(job_id=job.job_id, candidate_id=person.candidate_id,
                               status=STAGES[i % len(STAGES)],
                               source=["LinkedIn", "Naukri", "Referral", "Company Portal"][i % 4]))
        db.commit()


def timings(client, headers):
    stats = {}
    for path in ("/api/dashboard", "/api/analytics"):
        samples = []
        for i in range(33):
            start = perf_counter()
            response = client.get(path, headers=headers)
            elapsed = 1000 * (perf_counter() - start)
            response.raise_for_status()
            body = response.json()
            if body.get("kpis", body)["applications"] != N_APPLICATIONS:
                raise RuntimeError("Incorrect scoped application count.")
            if i >= 3:
                samples.append(elapsed)
        p95 = sorted(samples)[math.ceil(0.95 * len(samples)) - 1]
        stats[path] = {"measurements": len(samples), "median_ms": round(median(samples), 2),
                       "p95_ms": round(p95, 2), "max_ms": round(max(samples), 2),
                       "target_p95_below_ms": 2000, "meets_target": p95 < 2000}
    return {"method": "Authenticated in-process FastAPI TestClient GET, sequential, three warmups per route, "
                      "nearest-rank p95. Includes request handling and serialization. Excludes network, "
                      "browser rendering, concurrent load and AI generation.",
            "recruiter_applications": N_APPLICATIONS, "excluded_other_recruiter_applications": 10,
            "endpoints": stats}


def run(work):
    if "app.core.database" in sys.modules:
        raise RuntimeError("Use a fresh interpreter with python -m scripts.benchmark_m4.")
    os.environ.update(DATABASE_URL="sqlite:///" + (work / "fixtures.db").as_posix(),
                      UPLOAD_DIR=str(work / "uploads"), APP_ENV="development",
                      EMAIL_MODE="console", REQUIRE_EMAIL_VERIFICATION="false",
                      STUDIO_MODE="demo", STUDIO_LOCAL_AI_PORT="0", STUDIO_LOCAL_AI_TOKEN="",
                      STUDIO_OPENAI_API_KEY="", ATS_WEBHOOK_URL="", TRANSCRIPTION_URL="",
                      LLM_BASE_URL="", LLM_API_KEY="", MATCH_EMBEDDING_MODEL="",
                      COPILOT_WORKSPACE="original")
    from fastapi.testclient import TestClient
    from app.core.database import engine
    from app.main import app

    if engine.dialect.name != "sqlite" or Path(engine.url.database).resolve() != work / "fixtures.db":
        raise RuntimeError("Expected isolated SQLite fixture database.")

    def register(role, alias):
        response = client.post("/api/auth/register", json={
            "full_name": "Fixture User", "email": alias + "@example.test",
            "password": "Temporary-benchmark-27!", "role": role, "organization": "Fixture Labs"})
        response.raise_for_status()
        session = response.json()
        return session["user"]["user_id"], {"Authorization": "Bearer " + session["access_token"]}

    try:
        with TestClient(app) as client:
            _, candidate = register("candidate", "candidate")
            owner, recruiter = register("recruiter", "owner")
            outsider, _ = register("recruiter", "other")
            field_metrics = parsing(client, candidate)
            predictions = matching()
            seed(owner, outsider)
            latency = timings(client, recruiter)
        return {"dataset": "M4 synthetic fixtures v1", "parsing": field_metrics,
                "matching": predictions, "api": latency,
                "limits": "Synthetic checks only. No production resumes, scanned images, hiring outcomes, "
                          "browser load times or user satisfaction measured. Not evidence of real-world accuracy."}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON report file")
    args = parser.parse_args()
    if args.output and args.output.suffix.lower() != ".json":
        parser.error("Choose a JSON output path.")
    with TemporaryDirectory(prefix="copilot-benchmark-") as folder, chdir(folder):
        report = run(Path(folder).resolve())
    text = json.dumps(report, indent=2, ensure_ascii=True)
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
