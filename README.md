# Recruitment Copilot

A role-based recruitment application with a Next.js interface, a FastAPI backend and an optional Streamlit interface. Candidates can compare a resume with a job, build a learning plan and practice interview questions. Recruiters and moderators can review applications, examine the hiring funnel and export rankings.

## Public demonstration

[**Open Recruitment Copilot**](https://recruitment-copilot-jatin.onrender.com) · [Service health](https://recruitment-copilot-jatin.onrender.com/health)

Start with **Try resume parsing**. Choose a sample PDF or DOCX, compare the extracted profile with the source, then open **View learning plan**. For the recruiter view, choose **Hiring analytics** and filter by job. The free service can take a moment to wake up after inactivity.

**Dockerfile.demo** serves the interactive public demo. The server uses generated examples only. Explore the resume parser, job matches, analytics, course recommendations and multiple-choice practice without creating an account. Personal uploads, recording, account management and changes to shared data are disabled.

```sh
docker build -f Dockerfile.demo -t copilot-demo .
docker run --rm -p 127.0.0.1:10000:10000 copilot-demo
```

Visit [the local demo](http://127.0.0.1:10000). The readiness endpoint is `/health`.

## Full local application

- Start with [local setup and launchers](docs/LOCAL_SETUP.md). The source repository excludes installed dependencies, built front-end files, user databases, uploads, recordings, local models and private credentials. Build the website before using the Windows launchers.
- On Windows, run **Build-Website.cmd** and **Start-Next-Demo.cmd** to create an isolated demo database. The original project launcher requires a previously configured personal workspace.
- See [Milestone 4](docs/MILESTONE_4.md) for the workflow, scoring and limitations and [the benchmark report](docs/benchmark-m4.json) for synthetic evaluation data.
- Use `python -m pytest -q` after installing development requirements to run the isolated Python tests. Run `python -m scripts.benchmark_m4` to repeat the benchmark.

## Privacy and evaluation

Demo records are fictional. Protect real candidate data and configure authentication, storage, email delivery and backups before using the full application with real people. Scores are for human review. The synthetic checks measure behavior on small fixed examples and do not establish real-world hiring accuracy.
