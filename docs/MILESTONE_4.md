# Recruitment Copilot · Milestone 4

## Choose the right version

| What you want to show | How to open it | Data |
| --- | --- | --- |
| Work with your saved profiles, local AI and voice answers | Open **Recruitment Copilot - My Project** on the desktop, then [open the app](http://127.0.0.1:8501). Leave its window running. | The original SQLite database and uploads on this PC. |
| Show the whole workflow without revealing personal records | Extract the release ZIP to a separate folder and double-click **Start-Next-Demo.cmd**. Use the accounts printed by the launcher. | Isolated demo database on port 8513. Interview and ATS services are simulated. Python and an internet connection are needed for the first setup. |
| Show the Streamlit version | Close the desktop launcher with Ctrl+C, then run **Start-Classic.cmd** in the original folder. | The same saved accounts and records as the original. |

The Render demo uses fictional records. Sign-ins, resume uploads, microphone access, saved interviews, private reports and the local model stay in the full application. Avoid showing real candidate records without permission.

## A two-minute walkthrough

1. Open **Hiring analytics**. Pick one job and follow applicants from application to selection. Compare sources and required skills. Older applications are marked *Unknown* when the source was never recorded.
2. Search the **Candidate rankings** and open one row. Explain how the points are assigned. Use **Export rankings CSV** for the selected job. The export includes all rankings for that job. Keep real exports private.
3. Open **Learning plan**, select a profile and a verified role, then switch profiles while keeping the role fixed. Show a required skill, a course and its exercise. Select **Mark exercise complete**. Progress stays in that browser for that account, profile and role. Progress never rewrites the resume or raises a hiring score.
4. In the full local application, a candidate can open **Voice screening → New voice answer**. Get permission before recording. Record or upload audio, check the transcript and submit it. Browser dictation can send audio to a browser service. For local-only use, enter a transcript yourself and leave external transcription off. Staff use **Screening tools** to review the answer.
5. Finish in **Interview studio** or **Hiring reports**. A reviewer decides the next step. Press **Ctrl+K** in the Next.js workspace to switch pages quickly.

**Suggested opening**

“Recruitment Copilot helps candidates see what they can learn next and helps recruiters review applications. I’ll choose one role and compare two profiles. Each gets a different plan based on the skills missing from their resume. On the recruiter side, I can see the hiring funnel and explain each part of a candidate’s score. The team can check the evidence before making a decision.”

## Reading the results

- A complete ranking uses 40 points for skills, 30 for experience, 20 for education and 10 for interview results. The detail view shows the weight assessed so far. A partial score is provisional. Compare records with similar evidence and review missing details.
- Hiring success is the percentage of applications marked hired. The funnel uses current statuses. The match accuracy indicator compares the match threshold with recorded staff decisions on reviewed applications. It measures agreement with staff and can reflect their biases.
- Voice feedback averages technical accuracy, clarity and supporting evidence from the reviewed transcript. Confidence is an optional 1–5 self-rating, separate from scoring. No assessment of a person's accent, voice or personality is needed.
- The learning library covers 62 resources including courses, tutorials, guides and catalogs. For an unfamiliar skill, the plan can provide a catalog and a practice task. Check a provider's enrollment terms before starting.

## Benchmark record

| Measure | Guide target | Local observation |
| --- | --- | --- |
| Resume fields | ≥90% | 109/112 correct (97.32%) on eight generated PDFs and eight DOCX files. Three skill lists differed. |
| Candidate–job matching | ≥85% | 30/32 correct (93.75%) against fixed labels at a 70-point cutoff. Two false positives. |
| API response | Under 2 s | 95th percentile of 15.24 ms for dashboard, 37.42 ms for analytics. |
| Dashboard load | Under 3 s | One warm browser reload per role. Candidate 193 ms, recruiter 223 ms, moderator 288 ms. |
| Satisfaction | ≥85% | Awaiting real feedback. Ask users to rate their experience from 1 to 5 after the walkthrough. Report the share rating 4 or 5 with the number of responses. |

The examples are synthetic. The API test uses 200 accessible applications, 10 unrelated records and 30 timed requests per endpoint on one machine. It excludes network time, concurrent traffic and AI generation. The browser measurements are separate single runs. These are development checks, with no claim about live hiring accuracy or internet performance. The voice test used sample audio and a prepared transcript. Check physical microphone permission and transcription on your presentation device.

Read the [raw benchmark results](benchmark-m4.json). To repeat from the project folder with development dependencies installed, run these PowerShell commands.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.benchmark_m4 --output .tmp/benchmark-m4.json
```

The full browser suite uses a disposable database and the local model. Run `.\.venv\Scripts\python.exe -m scripts.test_website` after installing the web development dependencies and setting up local AI. The release ZIP excludes personal records, passwords, uploads, local models and installed packages. Keep the original project folder.

## Deploying the full service

The [deployment instructions](LOCAL_SETUP.md#deployment-template) describe the production Compose setup. Port 8000 serves the Next.js website and FastAPI together. Classic Streamlit stays on port 8501. The worker processes queued tasks. An empty production database starts independently of the desktop database.

1. Use a Docker-capable host with persistent PostgreSQL and upload storage. Configure the domain, HTTPS, moderator invite, SMTP verification and recovery. Keep all secrets in private server settings.
2. Check migrations and backups in staging. Test all three roles, permissions, recordings and deletion with synthetic data. Confirm the AI and ATS mode explicitly. The local Windows Qwen server is available only on the original computer. Cloud AI, transcription and live ATS each need an accessible provider configuration.
3. Run the container checks in the included CI workflow or start the production stack on a Docker host. Check the health route, an unauthenticated denial on the analytics endpoint and a complete test application before inviting real users.

Both Compose configurations passed validation. Docker Desktop was unavailable for the container run on this machine. The hosted entry point and SQLite upgrades passed local tests. A live PostgreSQL, SMTP, production AI and ATS deployment still requires verification.
