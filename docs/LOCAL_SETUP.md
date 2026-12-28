# Recruitment Copilot

## Milestone 4

See the [meeting guide and benchmark results](MILESTONE_4.md). From a candidate account, open **Learning plan** or **Voice screening**. Recruiters and moderators can open **Hiring analytics** to see the funnel, filter rankings by role and export results. Press **Ctrl+K** in the Next.js workspace to find a page.

Recruitment Copilot connects resume profiles, job applications, matching and interviews. The Windows launcher opens the Next.js website. FastAPI checks access and saves records in the original SQLite database. The **Interview studio** workspace covers Milestone 3, Parts D–G.

## Open your saved project on Windows

In the folder containing your original `recruitment_copilot.db`, double-click **Start-My-Project.cmd**. Keep the launcher window open. It starts the backend, the Milestone 3 worker and the website, then opens [My project](http://127.0.0.1:8501). If you open the launcher again while it is running, it reopens the same site.

Choose your usual workspace and sign in with your existing email and password. Candidates can open **My profiles** to see their saved resumes. When applying, check the profile name in the job dialog. Recruiters can manage postings and applicants. Moderators can check **Approval queue** and **Manage jobs**. Open **Interview studio** for interviews, feedback and reports. Sign out before sharing your screen or closing a shared computer.

Press **Ctrl+C** in the launcher to stop the project. On the first start the launcher saves a verified database snapshot in `.backups/before-milestone-3.db` before adding any tables. Resume files stay in `uploads`. Keep both private. The portable code ZIP excludes personal data. The launcher stops if the original database or saved accounts are missing.

### Which launcher to open

| File | Website | Records |
| --- | --- | --- |
| **Start-My-Project.cmd** or the existing desktop shortcut | Next.js on port 8501 | Your accounts, saved profiles and installed local AI |
| **Start-Classic.cmd** | Streamlit on port 8501 | The same data and AI. Stop the other launcher with Ctrl+C before switching. |
| **Start-Next-Demo.cmd** | Next.js on port 8513 | Fictional records with simulated interviews and ATS |
| **Start-Demo.cmd** | Streamlit on port 8513 | The same demo workspace |

For a presentation on a different machine, extract the shareable ZIP and open **Start-Next-Demo.cmd**. Use the sample recruiter sign-in shown in its window. The demo keeps its own database under `.demo`. Never enter real candidate information there. The first run on a fresh computer requires Python and internet access to install the Python packages. The saved project launcher requires the private database.

### Practice multiple-choice questions

Sign in as a candidate, open **Interview practice** and select **Multiple choice (MCQ)**. Pick a profile, optionally choose a job and set the length to 3–8 questions. Click **Create questions** (or **Create quiz** in the classic interface). Choose one option, then click **Check answer** to save your choice and see the explanation. Use **Next question** to continue.

The local bank contains 36 questions and prioritizes the job and profile skills. Practice works offline. Open **Saved practice sessions** to review checked answers and scores. These practice scores are separate from formal interviews and human reviews. For free-text responses, choose **Written answers**.

### Use free interview AI on this PC

The original launcher starts the local AI service automatically when installed. Look for the green **Local AI** badge in **Interview studio**. No paid API key or internet connection is needed for interview scoring after setup. The separate **Start-Demo.cmd** always runs the simulated exercise.

1. Sign in as **Institute / company**. Open **Interview studio → Candidates**. Select an existing applicant or add a fictional candidate.
2. Choose **Assign an interview → Local interview · no ATS export**, enter a role and click **Start interview**.
3. Choose **Record answers** or invite the candidate. Each submitted text answer is evaluated on this computer. Use **Reports** to review the feedback, check evidence and download a PDF.

The local model can make mistakes. A reviewer should check the actual answers and decide how to proceed. External ATS connections remain simulated, and no application status is sent to an employer. Existing interviews keep their original evaluation method. If scoring fails, retry the saved answer after restarting the project.

**Setup on another Windows x64 PC with a saved project** — Double-click **Setup-Free-AI.cmd** once. It downloads and verifies the [Qwen2.5 1.5B Instruct model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [llama.cpp Windows CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) in `.local-ai/` (about 1.15 GB of downloads). The model and runtime stay out of the source ZIP. Restart **Start-My-Project.cmd** after setup.

The backend calls the model over loopback, using a fresh local token per launch. It sends only the role and question count for question generation, then the role, question and answer for feedback. The launcher keeps the ATS in `STUDIO_MODE=demo` and records the evaluator separately as `evaluation_mode=local`. You can run `.\Start-My-Project.cmd --no-local-ai` for a session without the model. Explicitly configured `STUDIO_MODE=live` retains the separate paid provider configuration.

### Editing the Next.js website in VS Code

Open this folder and edit `web/app/page.tsx`, `web/welcome.tsx` or the corresponding role components in `web/`. The interface uses Tailwind, Motion, Three.js, Recharts and locally bundled fonts. It respects the operating system’s reduced motion preference and has a static illustration for devices without WebGL. The sample cards on the landing page contain fictional examples.

The prebuilt website runs locally without Node.js, WSL or Docker. After changing frontend source, stop the launcher, run **Build-Website.cmd** with Node.js and npm installed, then reopen **Start-My-Project.cmd**. The launcher serves the static export in `web/out` and the existing API on port 8000. If the export is missing, it opens Streamlit. Never copy the database, model, uploads, backups or environment files into the web directory.

From PowerShell in this folder after a build, use these checks. The browser suite needs the installed local model, Node.js and Microsoft Edge. It uses temporary synthetic records on ports 8128 and 8728.

```powershell
npm.cmd run typecheck --prefix web
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.test_website
```

## Start the Milestone 3 meeting demo on Windows

Open this folder in VS Code. It contains `Start-Demo.cmd`, `frontend`, `app` and `requirements.txt`. Double-click **Start-Demo.cmd** in File Explorer, or open a PowerShell terminal in the folder and run the following command.

```powershell
.\Start-Demo.cmd
```

The launcher expects Python on PATH. It creates a virtual environment and installs missing packages if needed. Keep the terminal open. Once it reports **Demo ready**, open [the website](http://127.0.0.1:8513). Choose a workspace, sign in, and select **Interview studio** in the sidebar.

| Select this workspace | Demo email | Password | What you can show |
| --- | --- | --- | --- |
| Institute / company | `demo.recruiter@example.test` | `Studio-Demo-2026!` | Overview, candidates, reports, human reviews, integrations |
| Candidate | `demo.candidate@example.test` | `Studio-Demo-2026!` | Samira Chen’s assigned QA interview, one question at a time |

Use a private browser window for the second account. The [backend health check](http://127.0.0.1:8013/health) should return `{"status":"ok"}`. You can inspect the [interactive API documentation](http://127.0.0.1:8013/docs) alongside the site. Press **Ctrl+C** in the launcher terminal to stop its services. If the ports are busy, use the already running site or run `.\.venv\Scripts\python.exe -m scripts.run_studio_demo --api-port 8023 --ui-port 8523` and open port 8523.

**Start-Demo.cmd** uses fictional accounts, the local database `.demo/interview-studio.db` and `.demo/uploads/`. It leaves your original recruitment database, uploaded resumes and `.env` separate. No Docker, WSL, MySQL account or API key is needed for this path. The initial state has 12 people, 16 applications, eight completed reports and four unfinished sessions. Restarting keeps saved progress. The [presentation script](MILESTONE_3_DEMO.md) includes a short walkthrough, a failed export you can retry, and a database query.

## How Studio works

1. In **Integrations**, test a demo adapter and choose **Sync now**. Repeating a seeded sync reports zero new people and three refreshed records. Search for Avery Morgan in **Candidates** to see two separate applications.
2. In **Overview → Start interview**, choose a person and an application. That selection fixes the role and destination. Choosing **Local interview** creates a report with no ATS delivery. You can also create a fresh candidate under **Candidates**.
3. On the candidate detail screen, select **Record interview answers** for an in-person interview. Alternatively, use **Invite candidate to answer online → Create invitation code** for an unlinked profile. Share the code privately. The candidate signs in with the matching email, opens **Interview studio → Enter an invitation code**, and accepts. The code expires after 24 hours, works once, and is replaced if reissued. The server stores its digest. The claim links the underlying profile and its assigned interviews to that account.
4. Save each answer. The server records the text before evaluation and returns the same saved result on an identical retry. A submitted answer is locked, including while a failed evaluation is retried. After signing back in, choose the same session to resume. Candidates receive progress and completion acknowledgements. Only authorized staff can retrieve a report.
5. In **Reports**, open a completed report, expand its evidence, and choose **Prepare downloads** to get the PDF or JSON. Save **Hold**, **Advance** or **Decline** as a separate human review. Reviews and delivery attempts do not rewrite the interview snapshot. [View a fictional sample PDF](Sample_Interview_Report.pdf).
6. In the report or **Integrations → ATS delivery queue**, check the exact application, approval status and delivery history. The worker checks the database every five seconds. Select **Refresh** to see new results. For the seeded failure, open Nina Patel’s Product Designer report, choose **Retry delivery**, then refresh. A confirmed delivery cannot be sent twice.

### What changed from the mentor examples

- The mentor’s diagram uses an inclusive threshold and the Python example uses a strict one. The backend rounds the mean of all validated scores to one decimal, then selects only if it exceeds `STUDIO_SELECTION_THRESHOLD` (default 7.0). Thus 7.04 → 7.0 → Rejected, and 7.06 → 7.1 → Selected. Each session stores the rule and rubric used. The raw mean remains in the report. The UI, PDF and ATS use the saved recommendation.
- A report requires every question to have a valid evaluation. Missing, boolean, non-finite and out-of-range scores fail validation. Five questions are the default. Demo evaluation uses length and explicit evidence markers to illustrate scoring. It cannot measure technical correctness or predict employment performance. Live generation and evaluation use the official OpenAI SDK with structured outputs. No failing live call becomes a demo result.
- Local candidate IDs, session and question UUIDs, external people and application/opportunity IDs are separate. The original sample passed a session ID for a candidate. Here `interview_logs` records the actual profile and session, and links to question and evaluation identifiers. Answers, scores and feedback sit on the ordered `studio_questions` records. Identity uniqueness includes the recruiter, provider, mode and external ID. Refreshing the same profile preserves local evidence.
- The report and its unique outbound job commit in one transaction. A worker claims an eligible job before contacting the provider. The operation ID depends on the report and target. A timed-out write or expired lease requires reconciliation. If the provider cannot confirm what happened, the job stays **Uncertain** for manual investigation. A changed application or removed profile blocks future delivery. Removing a profile detaches historical Studio records. Authorized staff retain the saved name, answers, reports and audit history. This operation does not erase those snapshots.
- Live exports require an authorized staff member to approve the exact report and application. **Selected** maps to a configured next step. It does not hire a candidate. The separate reviewer note does not silently override what will be sent. If the reviewer disagrees, keep the delivery unapproved. Some live transitions can trigger tenant automations such as emails.

## PostgreSQL demo and live configuration

With a working Docker engine, start PostgreSQL, the API, worker and Streamlit together from this folder.

```powershell
docker compose -f docker-compose.milestone3.yml up --build -d
docker compose -f docker-compose.milestone3.yml ps
```

Open [the Compose website](http://127.0.0.1:8501) and [API docs](http://127.0.0.1:8000/docs) with the same demo accounts. The API migrates a dedicated PostgreSQL 16 volume and seeds fictional examples before the worker starts. Run `docker compose -f docker-compose.milestone3.yml down` to stop the stack and keep the data. The Compose database password and moderator invite are for this local demo only.

For an existing PostgreSQL server, use a dedicated empty database and an untracked `.env` based on [the example](.env.example). Set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/hiringdb` with your own values. For a fresh checkout, create the environment once. The lock file reproduces the tested Windows Python 3.15 environment. On other systems use `requirements-dev.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.lock
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_studio_demo
```

For the manual PostgreSQL demo, start each line below in its own terminal from the same directory. Use ports 8000 and 8501. The worker also accepts `--once`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
.\.venv\Scripts\python.exe -m scripts.studio_worker
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Use Alembic for managed PostgreSQL databases. [db/schema.sql](db/schema.sql) is a standalone reference for an empty database. Choose one initialization method. SQLite uses the existing automatic table creation path. The worker and API must use the same database and mode.

For live use, start from a separate database, omit the seed and set `STUDIO_MODE=live`, `STUDIO_OPENAI_API_KEY` and `STUDIO_OPENAI_MODEL` in the server environment. Put approved numeric staff IDs from `GET /api/auth/me` in `STUDIO_LIVE_STAFF_IDS`, for example `[12,19]`. Self-registration alone grants no access to the shared live ATS credentials. Each deployment assumes one configured organization and one connection per provider. Use separate databases when switching tenants. Set `CORS_ORIGINS` to exact allowed origins, separated by commas, and restart the API and worker. The request limiter is per server process. Set up a shared rate limiter before scaling across processes.

The [provider guide](ats/README.md) explains OAuth, status mappings, regional endpoints and side effects. Greenhouse, Lever and Zoho have mock-tested live request implementations. Workday needs an approved tenant contract before live operations can be implemented. No external credentials are bundled. See [the checklist and verification results](MILESTONE_3_CHECKLIST.md).

## Build a copy to share

Run `.\.venv\Scripts\python.exe -m scripts.build_release` from the project folder to build `dist/RecruitmentCopilot_Milestone3.zip`. The builder compiles the Python sources and checks the archive. The ZIP contains the source, example configuration, database schema, migrations, tests, launcher and documentation. It excludes the installed environment, actual credentials, uploads and databases. Extract the ZIP to a short local path before using the launcher. The first run on a new machine needs internet access for dependencies.

## Existing recruitment data and earlier milestones

### Run the original local workspace on Windows

Open two PowerShell terminals in this folder to use the original database. On a new checkout, copy `.env.example` to `.env` only if you have no existing file. The SQLite example needs no database server. Use the worker command above in a third terminal for automatic Studio deliveries.

Terminal 1, start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2, start the frontend:

```powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

Open `http://localhost:8501`. The API status page is `http://127.0.0.1:8000/health`; interactive API documentation is at `http://127.0.0.1:8000/docs`.

If `.venv` does not exist, create it and install the packages:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Make accounts on the sign-in screen. Moderator registration requires the invite code in `.env` (`MODERATOR_INVITE_CODE`). The prepared demo uses `Copilot-Moderator-2026`. Change it before sharing the demo. A role is attached to an account; selecting another workspace at sign-in does not change the account role.

## Demo the full workflow

1. Create a Candidate account and upload a PDF or DOCX resume. Review extracted fields and correct them. The app saves the profile in SQLite and the original file under `uploads/`.
2. Create an Institute / Company account. Add a job description. A moderator account approves the job before candidates can see it.
3. As the candidate, browse the approved job in **Job matches**, submit an application, and track it in **My applications**.
4. As the company or moderator, review submitted applications and move them through Screened, Interview, Offered, Hired, or Rejected. A reviewer note is visible to the candidate.
5. Use candidate matching, interview practice, interview and voice-screening review, job approvals, and CSV reports to demonstrate the other milestones.

Company workspaces can review profiles submitted to their jobs. Candidates select the profile to submit under **Job matches**.

In the moderator workspace, open **Manage jobs**, find a posting by title, company, or ID, choose **Delete posting**, and confirm. Its applications, matches, skill-gap reports, approval and local ATS events are deleted together. Interview and screening records keep their content.

Evaluators / Moderators also have a **Delete candidate data** page. They can remove one profile with its linked local records or permanently delete the candidate's login account and all profiles owned by it. The form requires typing `DELETE`. This cannot remove copies already sent to an external ATS, and any files reported as needing manual cleanup should be checked in the configured upload folder.

The candidate application stages are explicit records. Match scores use stated skills and experience as a comparison aid; they are not automated hiring decisions.

## Resume extraction quality

The app reports whether key fields were found and recommends manual review where fields are missing. That is a completeness check, not an accuracy score. The parser has not been measured against a representative labelled dataset, so the mentor's 95% target is not claimed as achieved. Scanned-image PDFs need OCR, which is not included.

To evaluate extraction against human-labelled resumes, follow [the evaluation dataset instructions](data/evaluation/README.md). The tool reports field-specific exact-match, token-overlap, skill precision/recall/F1, and experience-year error. Use a consented and held-out test set before reporting accuracy.

## Account verification and password recovery

Local development keeps email verification off by default. Configure SMTP for verification and recovery. An isolated development demo can explicitly enable on-screen codes with SHOW_DEMO_EMAIL_CODES=true. Production compose enables verification and requires SMTP configuration; reset and verification codes are sent by email. Password reset codes are short-lived, single-use, and stored as hashes. Password changes revoke active sessions.

## Optional provider integrations

All provider URLs and keys are blank by default. The demo uses local interview-question templates and a local mock ATS event log, and does not send candidate data outside the app.

- **ATS webhook:** Configure `ATS_WEBHOOK_URL` and optional `ATS_WEBHOOK_TOKEN`. A recruiter/evaluator must explicitly select external sync. The external payload includes candidate name/email, job identifiers/title, and listed skills.
- **Speech-to-text:** Configure `TRANSCRIPTION_URL` and optional `TRANSCRIPTION_API_KEY`. The reviewer must check the candidate-consent box before audio is sent. Without an enabled provider, reviewers can enter a transcript manually.
- **LLM question generation:** Configure `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`. The candidate must opt in; the request sends the role title and skill names, not candidate name or email.
- **Email:** Configure SMTP settings to send verification and password-reset codes. Showing codes in a private local demo requires SHOW_DEMO_EMAIL_CODES=true.

Review each provider's data retention and privacy terms before enabling it. The integration status endpoint is `GET /api/integrations/status`; it returns configuration flags and does not expose secrets.

## Docker for a local meeting demo

With Docker Desktop running, start the SQLite containers:

```powershell
docker compose up --build
```

Open [Next.js](http://127.0.0.1:8000) or [classic Streamlit](http://127.0.0.1:8501). The Docker database and uploads use a separate persistent volume. Keep the desktop launcher closed while running these containers because they use the same ports. Stop with `Ctrl+C`. Running `docker compose down` removes containers and keeps the volume.

## Deployment template

`docker-compose.production.yml` runs PostgreSQL, the Next.js export and API, a background worker and classic Streamlit. It applies migrations and requires SMTP for account verification and recovery. The hosted interactive preview uses fictional data and runs separately from this stack.

1. Copy and edit the production environment file:

   ```powershell
   Copy-Item .env.production.example .env.production
   ```

2. Replace every `CHANGE_ME` value. Use distinct, long random passwords. `DATABASE_URL` must use the same database password as `POSTGRES_PASSWORD`; percent-encode characters that have special meaning in URLs. Keep `.env.production` private.
3. Start the stack:

   ```powershell
   docker compose --env-file .env.production -f docker-compose.production.yml up --build -d
   ```

4. Check health and logs:

   ```powershell
   docker compose --env-file .env.production -f docker-compose.production.yml ps
   docker compose --env-file .env.production -f docker-compose.production.yml logs -f api
   ```

Point the HTTPS reverse proxy at port 8000 for the Next.js website and API on one origin. Set `FRONTEND_BASE_URL` and `CORS_ORIGINS` to the exact HTTPS origin. Keep the optional classic interface on port 8501 private. Back up PostgreSQL and `/data/uploads` separately and restrict access to those backups. The template has not received an external security audit.

## Database and migrations

The meeting demo is set to `sqlite:///./recruitment_copilot.db`; it does not need a MySQL account or WSL. Keep this file together with `uploads/` when moving the demo. Both can contain candidate information and are ignored by Git. PostgreSQL is used by the production Compose template. A MySQL sample connection string remains in `.env.mysql.example`, but PostgreSQL migrations and Docker production setup are the supported deployment path.

## API map

- Accounts: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`, `/api/auth/logout`, `/api/auth/verify-email`, `/api/auth/verification/request`, `/api/auth/password-reset/request`, `/api/auth/password-reset/confirm`
- Profiles and jobs: `/api/upload_resume`, `/api/candidates`, `/api/jobs`, `/api/upload_jd`
- Candidate data deletion: `DELETE /api/candidates/{candidate_id}?delete_account=false` (Evaluator / Moderator only; set `delete_account=true` to remove the linked candidate login and all its profiles)
- Matching and applications: `/api/match_candidates`, `/api/matches`, `/api/skill_gap`, `/api/applications`
- Interviews and review: `/api/interview_questions`, `/api/interview_simulation`, `/api/interview/sessions`, `/api/screening`, `/api/approvals`
- Integrations and reports: `/api/ats/sync`, `/api/ats/events`, `/api/integrations/status`, `/api/dashboard`, `/api/reports/candidates.csv`

## Tests

The test suite uses synthetic accounts, generated resumes, and a temporary SQLite database. It does not read the prepared meeting database or existing uploaded files.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The resume parser evaluation tool is separate from the automated tests and requires a human-labelled dataset.

See [the earlier milestone walkthrough](meeting_demo_script.md) or [the Milestone 3 presentation script](MILESTONE_3_DEMO.md).

## Milestone 2 matching

Open Company → Candidates & matching, choose a job, and run the match. Expand Score details to see the four weights. Required skills contribute 40%, similarity 30%, experience 20%, and education 10%. The mentor's degree rule awards 100 for B.Tech, M.Tech, MCA or PhD and 50 otherwise. Jobs without a minimum experience requirement receive full experience credit. Each missing required skill has a learning suggestion. Rerun a saved comparison to update its score.

The standard installation uses cosine similarity between vectors of normalized skills. For the mentor's sentence embedding mode, use an environment with PyTorch support, install sentence-transformers, download all-MiniLM-L6-v2 or all-mpnet-base-v2 to a local directory, set MATCH_EMBEDDING_MODEL in the backend .env to its directory, and restart the API. The score table shows which method ran. Measuring the 85% target requires candidate/job pairs with independent relevance labels.
