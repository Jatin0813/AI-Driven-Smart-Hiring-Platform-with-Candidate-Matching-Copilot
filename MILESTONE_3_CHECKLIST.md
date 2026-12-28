# Milestone 3 acceptance checklist

The mentor’s `Milestone_3.md` defines Parts D–G. The project retains its original FastAPI, Streamlit and SQLAlchemy structure. The working report generator is in `interview/reports.py`, synchronization in `ats/workflow.py`, and persistence uses the existing SQLAlchemy session. The example’s `ats_source` is stored as `provider` with additional owner and mode columns, and exposed as `ats_source` on the candidate API.

| Step | Delivered behavior | Implementation | Verification |
| --- | --- | --- | --- |
| 12 | A complete interview produces one saved report with evidence, PDF and JSON. Reviews have their own history. | [Scoring and PDF](interview/reports.py), [lifecycle](interview/service.py), [routes](interview/api.py) | [Scoring boundaries, privacy, retry, PDF and review tests](tests/test_interview_m3.py) |
| 13 | Shared TLS transport, bounded reads, rate limits, safe errors and session cleanup. | [Base client](ats/base.py), [settings](ats/config.py), [factory](ats/factory.py) | [Synthetic request and failure cases](tests/test_ats_m3.py) |
| 14 | Greenhouse Harvest v3 bearer OAuth, person and application import, creation, same-job move or rejection. | [Greenhouse](ats/greenhouse.py) | Mock-tested authentication, linked pagination and request bodies. Live organization scopes and stage IDs needed. |
| 15 | Lever API-key Basic or OAuth, contacts grouped separately from opportunity IDs, creation and stage/archive mapping. | [Lever](ats/lever.py) | Mock-tested authentication, cursor pagination and exact opportunity actions. Live stage and archive IDs needed. |
| 16 | Workday demo supports import, creation and simulated updates. Live adapter reports the missing contract. | [Workday](ats/workday.py), [fictional adapter](ats/demo.py) | Tested unconfigured and demo behavior. Live use needs the tenant service/version, endpoint, grant, security domains, application IDs, transitions and reconciliation read. |
| 17 | Regional Zoho OAuth, candidate import and creation, application metadata and job-scoped status updates. | [Zoho Recruit](ats/zoho.py) | Mock-tested paging, field and status mapping. Live tenant API field names and allowed status values needed. |
| 18 | Scoped upserts, separate application records, create/update/skip/failure counts, partial import history. | [Importer](ats/workflow.py), [operations API](db/api.py) | [Repeated imports and partial failure](tests/test_studio_workflow.py) |
| 19 | One job per linked report, staff approval for live writes, target revalidation, atomic worker lease, guarded retries and reconciliation. | [Delivery](ats/workflow.py), [runner](scripts/studio_worker.py) | [No duplicate delivery, approval, failure, expired lease, removed or changed targets](tests/test_studio_workflow.py) |
| 20 | Three core POST routes, resumable assigned interviews, staff-facilitated recording, report retrieval and integration controls. | [FastAPI](app/main.py), [interview API](interview/api.py), [Studio](frontend/studio.py) | [UI tests](tests/test_studio_ui.py), [API journey](tests/test_studio_workflow.py), [presentation](docs/MILESTONE_3_DEMO.md) |
| Database | Local candidate references, scoped `ats_candidates`, `interview_logs`, stable question IDs, saved evaluations, reviews, invitations, sync history and delivery jobs. | [PostgreSQL DDL](db/schema.sql), [migration](migrations/versions/0006_interview_studio.py), [interviews](interview/models.py), [ATS models](db/models.py) | PostgreSQL 16.16 migration and independent DDL creation produced the same 24 application tables. A second seed left the counts unchanged. |

## Verification performed on Windows

The following commands run from the project folder with the virtual environment installed. The browser checks used the local fictional workspace. The two databases use the same application services.

| Command or check | Observed result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q --tb=short` | 86 tests passed using temporary SQLite data and mocked external calls. PyMuPDF emitted a deprecation warning about Python’s ByteString alias. |
| `.\.venv\Scripts\python.exe -m mypy --ignore-missing-imports --explicit-package-bases frontend` | Both frontend modules passed. |
| `.\.venv\Scripts\python.exe -m compileall -q app interview ats db frontend scripts` | Python compilation passed. Streamlit serves Python directly and has no JavaScript production build. |
| `.\.venv\Scripts\python.exe -m scripts.build_release` | Portable ZIP build compiles source files and checks archive integrity. |
| `.\.venv\Scripts\python.exe -m pip check` | No broken dependencies. The Windows lock file also resolved locally with `pip install --dry-run --no-index -r requirements-windows.lock`. |
| `.\.venv\Scripts\python.exe -m alembic upgrade head` on an empty PostgreSQL 16.16 cluster | Reached `0006_interview_studio`. The earlier long revision now fits the PostgreSQL version column. |
| `.\.venv\Scripts\python.exe -m scripts.seed_studio_demo` twice and `.\.venv\Scripts\python.exe -m scripts.studio_worker --once` | 12 candidates, 16 ATS applications, 12 interviews, 8 reports, 4 Selected and 4 Rejected. One of eight jobs has a controlled retryable failure. |
| `.\.venv\Scripts\python.exe -m pytest tests/test_studio_workflow.py tests/test_milestone_workflows.py -q --tb=short` | 9 passed against a dedicated local PostgreSQL database. To repeat, set `STUDIO_TEST_DATABASE_URL` to an empty local `postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/studiotests` database. Tests write fictional records. [CI configuration](.github/workflows/tests.yml) uses an isolated service. |
| `.\Start-Demo.cmd` | Streamlit, FastAPI and the worker started. Login and the seeded Nina Patel report were verified over the local API. |
| Browser and PDF | Reviewed the report at 390, 768 and 1440 px, corrected tablet score clipping, exercised recruiter navigation, search, resume and download preparation. Downloaded a sample through FastAPI and checked all three [PDF pages](docs/Sample_Interview_Report.pdf). |
| `docker compose -f docker-compose.milestone3.yml config --quiet` and `docker compose --env-file .env.production.example -f docker-compose.production.yml config --quiet` | Both configurations validated. The Docker engine was unavailable and WSL was absent. Container image builds and a container runtime test remain unverified. PostgreSQL ran independently of Docker. |

## Configuration boundaries

The four ATS demos make no provider requests. Candidate creation is available through connector methods where supported. The Studio form creates a local profile. Pushing a new person to an external ATS is a separate operation. No paid model request, real integration write, candidate email or actual hire was performed. The [provider guide](ats/README.md) links to the vendor contracts and lists the exact settings and known transition side effects. The [README](README.md) covers demo logins, live access, retention, and the decision rule.
