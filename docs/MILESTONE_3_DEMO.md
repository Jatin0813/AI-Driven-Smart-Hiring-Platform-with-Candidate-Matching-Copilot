# Milestone 3 meeting walkthrough

Allow about three minutes. Start **Start-Demo.cmd** in the project folder before the meeting. Leave that window open. Visit [Recruitment Copilot](http://127.0.0.1:8513) and sign in under **Institute / company** as `demo.recruiter@example.test` with `Studio-Demo-2026!`. Open **Interview studio**. For the candidate view, open a private window and sign in under **Candidate** as `demo.candidate@example.test` using the same password.

## What to say and show

**1. Overview.** “This is Recruitment Copilot. Milestone 3 takes a candidate from an interview to a saved report and then to an applicant tracking system, or ATS. Today I’m using fictional people and simulated scoring and ATS connections. The website, backend and database are running locally.”

**2. Integrations.** Choose **Greenhouse → Test connection → Sync now**. Repeat the sync. “We already imported these three candidates. The second import shows zero created and three updated. We use the ID from each system to recognize a person even if a name changes.”

**3. Candidates.** Search for **Avery Morgan**, open the profile and show both applications. “Avery has applied for two roles. When I create an interview, I choose one application. The outcome goes only to that application.” For a new interview, expand **Assign an interview**, choose **Platform Engineer**, then select **Start interview**. Use **Record interview answers** to enter answers as the recruiter, or show the invitation option on an unlinked profile.

**4. Candidate window.** Open **Interview studio** as Samira Chen. “The candidate sees one question at a time. Once I submit an answer, the server saves it before evaluating it. If I come back later, I can continue where I left off. Candidates see their progress. Detailed scores stay with the recruiting team.”

For a short demo, save one answer and click **Refresh** to show question two. To finish live, answer all five. Example responses for Samira’s QA Engineer interview follow. Use them only for the fictional demonstration.

1. “I built a test suite for a shopping cart. I compared totals before and after removing an item because rounding errors affected refunds. The tests caught a repeated discount. After the fix, I ran all checkout scenarios again and validated every total against the invoice.”
2. “I would ask for an example of the expected checkout flow. I would compare the current product with the written requirements, agree on the result with the product owner and test the highest-risk payment cases first because a failed payment can cost the customer money.”
3. “A test failed intermittently. I compared timestamps and learned that the page loaded before the payment service responded. I implemented a wait for the actual response and tested the slowest case. The result was a reliable test without adding a fixed delay.”
4. “In one project I chose a small release test because we had only one hour. I built checks for payment, cancellation and refunds. I measured coverage against the recent changes, explained which areas were still untested and asked the release owner to accept the remaining risk.”
5. “I would share the test environment, cases, expected behavior and result. For example, I compared our report with support tickets because automated tests missed a browser issue. We added the browser to the next test cycle and validated the fix on two devices.”

**5. Recruiter window.** Click **Refresh → Reports**. Open **Nina Patel · Product Designer** or Samira’s finished report. Expand question one and choose **Prepare downloads → Download PDF**. “The final report shows each answer, the evidence and feedback. We average the validated scores, round to one decimal and apply a strict threshold. Exactly 7.0 is Rejected. Nina scored 7.5, so the recommendation is Selected. A human reviewer records a separate decision. The recommendation alone does not hire anyone.”

**6. Failure and recovery.** Open Nina’s report and show the Lever panel. “We deliberately made this first delivery fail. The report is still available. I can retry the delivery without scoring the interview again.” Choose **Retry delivery**, wait five seconds and click **Refresh**. The worker should show **Delivered** on attempt two. “Live updates need approval. When delivery is uncertain, the system checks the provider before trying another write.”

**7. Backend.** Open [API documentation](http://127.0.0.1:8013/docs) and point out `POST /start-interview`, `POST /submit-answer` and `POST /final-report`. “Streamlit displays the screens, FastAPI applies the rules, and the database stores the answers, reports and delivery history. We tested PostgreSQL as well as the lightweight SQLite setup I’m showing today.”

## Show database evidence

In a second PowerShell terminal at the project root, this read-only command lists the saved recommendation and separate delivery state for each fictional report.

```powershell
.\.venv\Scripts\python.exe -m sqlite3 .demo/interview-studio.db "SELECT s.candidate_name, s.role, json_extract(r.snapshot, '$.final_score') AS score, json_extract(r.snapshot, '$.recommendation') AS recommendation, e.provider, e.state, e.attempts FROM studio_reports r JOIN studio_sessions s ON r.session_id=s.session_id LEFT JOIN ats_export_jobs e ON e.report_id=r.report_id ORDER BY r.created_at DESC;"
```

For the PostgreSQL Compose demo, use the following command instead.

```powershell
docker compose -f docker-compose.milestone3.yml exec postgres psql -U copilot -d hiringdb -c "SELECT s.candidate_name, s.role, r.snapshot->>'final_score' AS score, r.snapshot->>'recommendation' AS recommendation, e.provider, e.state, e.attempts FROM studio_reports r JOIN studio_sessions s ON r.session_id=s.session_id LEFT JOIN ats_export_jobs e ON e.report_id=r.report_id ORDER BY r.created_at DESC;"
```

## Rehearse without losing your progress

The simulated failure is deliberately one-time. After you fix it, it stays delivered. For another fresh demonstration, stop the launcher, rename the `.demo` folder to an unused backup name, then start **Start-Demo.cmd** again. This creates a fresh demonstration while keeping your previous records in the renamed folder. The [sample PDF](Sample_Interview_Report.pdf) is also available offline.
