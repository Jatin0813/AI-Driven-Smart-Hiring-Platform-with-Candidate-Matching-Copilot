"""Seed fictional data through real services. Safe to repeat; demo mode only."""
from sqlalchemy import select, update

from app.main import create_tables
from app.core.config import settings as app_settings
from app.core.database import SessionLocal
from app.models import User, Candidate
from app.services.security import hash_password
from ats import get_client
from ats.demo import PEOPLE
from ats.workflow import import_candidates, run_export
from db.models import ATSCandidate, ATSApplication, ExportJob
from interview.config import settings
from interview.models import StudioSession, InterviewReport
from interview import service

DEMO_PASSWORD = "Studio-Demo-2026!"
STRONG_ANSWER = (
    "In my project I built a service to process application records. I compared two alternatives because "
    "accuracy and response time mattered. I implemented validation and tested invalid inputs, timeout cases, "
    "and concurrent requests. I measured the result with a repeatable test and improved reliability by "
    "saving work before calling external systems. The trade-off was extra database writes. I learned to "
    "document assumptions and validate the outcome with the team."
)


# Each sample follows the five default prompts in order. Actual scores come
# from the normal evaluator and report generator, never from seeded grades.
ANSWERS = {
    "greenhouse": {
        1: (
            STRONG_ANSWER,
            "For example, our support team needed faster searches. I compared a cache with an extra database index because a stale order could mislead the team. I tested both against a week of searches. The index reduced slow lookups without introducing stale results.",
            "A customer occasionally received two receipts. I built a replay script and compared the logs for successful and timed-out requests. I implemented an order key because retries reused the same order. Repeated tests reduced duplicate receipts to zero on that sample.",
            "During a checkout project I compared immediate email with a queue. I picked the queue because the provider sometimes paused. A load test showed a shorter checkout time, but I learned to alert support when the oldest email was waiting over five minutes.",
            "I would test one normal request, malformed data and a timeout. On my last project I measured the slowest requests because an average hid peak delays. I shared the result with support, explained the limits of our staging data and proposed a monitored rollout.",
        ),
        2: (
            "I helped put monthly sales totals into a spreadsheet and made a chart for the team meeting.",
            "I would ask the manager which region matters and start with a summary by month.",
            "Once two totals disagreed. I copied the newer spreadsheet and the chart looked right again.",
            "I usually focus on finishing the dashboard by Friday because the sales team needs it then.",
            "I would check a few rows, then email the chart with a short note about the trend.",
        ),
    },
    "lever": {
        1: (
            "I designed a shorter booking form for a community center. I built a clickable prototype and compared completion times because visitors often stopped on the address page. I tested with eight volunteers. Clearer labels and an optional address reduced abandoned bookings from five to two in that group.",
            "I would start with an example of a recent failed booking. I would interview the desk staff and test two rough sketches with visitors because the quickest option for staff might confuse new visitors. I would measure the outcome by how many people finish unaided.",
            "Several visitors missed an error message. I compared screen recordings and found that the message appeared above the visible form. I developed an inline alternative and tested it with keyboard navigation. Every participant in the second round corrected the error, though I learned we needed a larger sample.",
            "In our booking project I postponed a calendar redesign because it needed more accessibility checks. I changed the date labels first, tested that users could return to the previous step and measured booking errors. The smaller release improved completion without risking keyboard support.",
            "I would share the prototype, key observations and open questions together. For example, I compared two button labels and tested both with first-time visitors because staff knew the old wording. I would explain the result alongside the sample size and schedule a follow-up with returning visitors.",
        ),
        2: (
            "I built a portfolio page with filters for a student society. Members said it looked cleaner.",
            "I would ask for a screenshot of a similar site and choose a component library that looks close.",
            "The menu once covered the logo. I adjusted the padding and checked the layout on my laptop.",
            "I prefer an existing theme because I can ship faster. Customizing the mobile version would come later.",
            "I usually test the main screen in my browser and send a screenshot to the designer.",
        ),
        3: ("I rewrote a guide to setting up a local test database. I watched two new teammates follow it and added an example showing the expected output after each step.",),
    },
    "workday": {
        1: (
            "I built a daily dispatch report for two warehouses. I compared promised and actual departure times because managers wanted to find late shifts. I validated timestamps with the floor supervisors. Moving one packing station reduced the median delay from eighteen minutes to eleven.",
            "I would ask dispatchers for an example of a late shipment and trace the handoffs. I would compare staffing changes with a revised pickup schedule because either could affect costs. I would test one change at one depot and measure the result across two similar weeks.",
            "A new shift appeared unusually slow. I compared scanner timestamps with paper logs and learned that one scanner used the wrong time zone. I implemented a conversion rule and tested it around midnight. The corrected report showed both shifts had similar performance.",
            "We needed a quicker stock count before a holiday. I proposed a sample check because a complete count would stop dispatch. I built a list of high-value items, tested it on last month's discrepancies and measured the outcome. We kept full counts for items with frequent errors.",
            "I would validate the figures with two shift leads before sharing a weekly chart. In one project I compared actual pickups with scanned parcels because a missing scan could resemble a missed pickup. I explained the result in plain language and asked operators to flag exceptions.",
        ),
        2: (
            "I maintained a task list for a college event and sent reminders to the volunteers.",
            "I would ask the organizer for the due date and make a checklist of things to finish.",
            "A speaker canceled once. I asked a friend to fill the slot and updated the agenda.",
            "I like to reserve the venue early because popular times disappear quickly.",
            "I would send a weekly update listing completed tasks and mention any delays in the next meeting.",
        ),
        3: ("I set up onboarding calls for new customers and wrote down the questions that came up most often. We added a checklist to the welcome email and tracked repeat questions.",),
    },
    "zoho": {
        1: (
            "I built a daily pipeline for shop orders. I compared full reloads with incremental processing because the source was growing quickly. I tested delayed orders and refunds against the finance ledger. Incremental loads reduced runtime from forty minutes to eight on our largest sample.",
            "I would ask finance for an example of a disputed order and agree on how to handle refunds. I would test batch and streaming options against the same data because the operations team needs predictable costs. I would document the result and the acceptable reporting delay.",
            "An overnight import doubled the reported revenue for one shop. I compared file IDs and found a repeated upload. I implemented a file ledger and tested duplicate and partial uploads. The change reduced repeated rows to zero in a replay of the previous month.",
            "A near-real-time dashboard would cost more to maintain. I proposed an hourly refresh because sales managers reviewed figures between meetings. I built a trial and measured how often decisions waited for data. The result supported hourly updates, with a manual refresh during promotions.",
            "I would validate totals, unique order IDs and late records before publishing a report. For example, I compared a sample with finance because refunds can arrive after month-end. I would explain how the adjustment changed the result and share a link to the reconciliation notes.",
        ),
        2: (
            "I drafted social posts for a local bookstore. The owner liked the seasonal campaign.",
            "I would ask which titles to promote and use the channel where the shop already has followers.",
            "A newsletter link stopped working. I replaced it on our website and asked a coworker to try it.",
            "I would use an existing template because making a new design takes longer.",
            "I would measure the number of likes and send the best-performing post to the owner.",
        ),
        3: ("I built a reading list for a mobile app. I tested it in airplane mode and compared the saved books after reconnecting to make sure offline changes survived.",),
    },
}


def main():
    if settings.mode != "demo" or app_settings.app_env.strip().casefold() in {"prod", "production", "live"}:
        raise SystemExit("Demo seed is disabled in production or live mode.")
    create_tables()
    with SessionLocal() as db:
        accounts = {}
        for role in ("recruiter", "candidate"):
            email = f"demo.{role}@example.test"
            account = db.scalar(select(User).where(User.email == email))
            if account is None:
                account = User(full_name="Samira Chen" if role == "candidate" else "Demo Recruiter", email=email, role=role,
                               password_hash=hash_password(DEMO_PASSWORD), organization="Fictional Studio")
                db.add(account)
                db.commit()
            elif account.role != role or account.organization != "Fictional Studio":
                raise SystemExit("A demo address is already used by another account.")
            accounts[role] = account
        recruiter = accounts["recruiter"]
        for provider, people in PEOPLE.items():
            fixture_ids = {f"demo-{provider}-candidate-{number}": number for number in people}
            profiles = select(ATSCandidate).where(ATSCandidate.owner_user_id == recruiter.user_id,
                ATSCandidate.provider == provider, ATSCandidate.mode == "demo", ATSCandidate.external_id.in_(fixture_ids))
            mappings = db.scalars(profiles).all()
            if len(mappings) != len(people):
                with get_client(provider, "demo") as client:
                    event = import_candidates(db, recruiter, provider, "demo", client)
                if event.status != "completed":
                    raise SystemExit(f"Could not prepare all demo profiles for {provider}.")
                mappings = db.scalars(profiles).all()
            for mapping in mappings:
                number = fixture_ids[mapping.external_id]
                candidate = db.get(Candidate, mapping.candidate_id)
                if mapping.external_id == "demo-greenhouse-candidate-3" and candidate.owner_user_id is None:
                    db.execute(update(Candidate).where(Candidate.candidate_id == mapping.candidate_id,
                        Candidate.owner_user_id.is_(None)).values(owner_user_id=accounts["candidate"].user_id))
                    db.commit()
                existing = db.scalar(select(StudioSession).where(StudioSession.candidate_id == candidate.candidate_id,
                    StudioSession.recruiter_id == recruiter.user_id))
                if existing:
                    continue
                target = db.scalar(select(ATSApplication).where(ATSApplication.ats_candidate_id == mapping.id,
                    ATSApplication.external_id == f"demo-{provider}-application-{number}"))
                if target is None:
                    raise SystemExit(f"Missing demo application for {mapping.external_id}. Refresh the demo integration.")
                session = service.create_session(db, candidate, recruiter.user_id, target.role, target.application_id)
                questions = service.questions_for(db, session.session_id)
                if number == 3:
                    if provider != "greenhouse" and len(questions) > 1:
                        service.submit_answer(db, session, questions[0].question_id, ANSWERS[provider][number][0])
                    continue
                samples = ANSWERS[provider][number]
                for position, question in enumerate(questions):
                    service.submit_answer(db, session, question.question_id, samples[position % len(samples)])
                report = db.scalar(select(InterviewReport).where(InterviewReport.session_id == session.session_id))
                job = db.scalar(select(ExportJob).where(ExportJob.report_id == report.report_id))
                job.simulate_failure_once = mapping.external_id == "demo-lever-candidate-1"
                db.commit()
                run_export(db, job.id)
    print("Fictional Studio demo ready: recruiter and candidate accounts, four providers, reports and retry example.")


if __name__ == "__main__":
    main()
