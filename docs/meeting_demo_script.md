# Short meeting walkthrough

## Before the meeting

1. Start the backend and Streamlit using the two commands in the README.
2. Create three accounts from the sign-in page: Candidate, Institute / company, and Evaluator / moderator. Use `Copilot-Moderator-2026` for the local evaluator invite unless you changed it in `.env`.
3. Use a synthetic or approved sample resume. Do not display a real person's resume without permission.

## What to say

“This is Recruitment Copilot. It has three workspaces because candidates, companies, and evaluators do different jobs. Each account has a role, and the backend checks that role before it allows an action.

First, I’ll show the candidate workspace. The candidate uploads a PDF or Word resume. The app reads the text, creates a profile, and lets the candidate correct it. The database stores the profile and the file location, while the uploaded document stays in the uploads folder.

Next, the company can add a job description. It starts as pending review. The evaluator checks it and approves it before it appears as an open job. The company can compare profiles with the job’s skills and experience. The score shows which requirements matched and which skills are missing. It is a simple, explainable comparison to help a person review the profile; it does not decide who gets hired. The candidate can apply to an approved job, track the application, or withdraw it while it is still under review. The company and evaluator can move applications through screening, interview, offer, hire, or rejection, and leave a note for the candidate.

The candidate can practice with questions based on the job and save answers. A company can save a screening recording or transcript. The evaluator can add a human review. The ATS button writes to a local mock integration record, so today’s demo does not send data to a real hiring service.

Finally, the dashboards summarize saved profiles, applications, and review stages, and the reports can be downloaded as a CSV file. The local version uses SQLite, so no database server is needed.”

## If asked about accuracy or AI

“Resume extraction uses text parsing and skill aliases. The app flags missing fields, but that is a completeness check. We have not measured the 95 percent goal against a representative labeled resume set yet, so I’m not claiming that number. Matching is rule based and explainable. The evaluation script can measure extraction against a human-labelled set. Real ATS delivery, automatic speech transcription, email delivery, and an LLM provider are configurable extension points; they remain off unless configured, and external data sharing requires consent in the workflow.”
