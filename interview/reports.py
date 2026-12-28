"""Deterministic decisions and PDFs generated from the exact immutable snapshot."""
from datetime import timezone
from html import escape
from io import BytesIO
import re
from statistics import mean

import pymupdf as fitz

from interview.config import evaluation_mode
from interview.models import StudioQuestion, StudioSession, now_utc
from interview.schemas import Evaluation


def calculate_result(scores: list[float], *, total_required: int, threshold: float) -> dict:
    if not scores or total_required <= 0 or len(scores) != total_required:
        raise ValueError("Every required question must have a valid evaluation before finalization.")
    valid = [Evaluation(score=score, feedback="Validated recorded evaluation.").score for score in scores]
    raw = mean(valid)
    final = round(raw, 1)
    return {"raw_average": raw, "final_score": final, "recommendation": "Selected" if final > threshold else "Rejected"}


def build_snapshot(session: StudioSession, questions: list[StudioQuestion], report_id: str) -> dict:
    ordered = sorted(questions, key=lambda q: q.position)
    if any(q.status != "evaluated" or q.score is None or not (q.answer or "").strip()
           or not q.evaluation_id or q.evaluated_at is None or q.position != position
           for position, q in enumerate(ordered, 1)):
        raise ValueError("Interview is incomplete; finish all required evaluations first.")
    for question in ordered:
        Evaluation(score=question.score, feedback=question.feedback, evidence=question.evidence)
    decision = calculate_result([q.score for q in ordered], total_required=session.total_questions,
                                threshold=session.selection_threshold)
    return {
        "report_id": report_id, "session_id": session.session_id, "candidate_id": session.candidate_id,
        "candidate": session.candidate_name, "role": session.role, **decision,
        "questions_answered": len(ordered), "total_questions": session.total_questions,
        "generated_at": now_utc().astimezone(timezone.utc).isoformat(),
        "mode": session.mode, "model": session.model, "rubric_version": session.rubric_version,
        "evaluation_mode": evaluation_mode(session.mode, session.model),
        "threshold": session.selection_threshold,
        "decision_rule": "round(mean(valid_question_scores), 1) > threshold",
        "questions": [{"question_id": q.question_id, "position": q.position, "question": q.question,
                       "answer": q.answer, "score": q.score, "feedback": q.feedback, "evidence": q.evidence,
                       "evaluation_id": q.evaluation_id, "model": q.model, "rubric_version": q.rubric_version,
                       "evaluated_at": (q.evaluated_at.astimezone(timezone.utc) if q.evaluated_at.tzinfo
                                        else q.evaluated_at.replace(tzinfo=timezone.utc)).isoformat()}
                      for q in ordered],
    }


def render_pdf(snapshot: dict) -> bytes:
    """Flowing HTML handles long answers across pages without clipping/truncation."""
    def text(value, width=36):
        # MuPDF's HTML engine clips an unbroken URL or identifier at the right
        # margin. Add soft break opportunities before escaping untrusted text.
        def wrap(match):
            token = match.group()
            return "\u200b".join(token[i:i + width] for i in range(0, len(token), width))
        wrapped = re.sub(r"\S{" + str(width + 1) + r",}", wrap, str(value))
        return escape(wrapped).replace("\n", "<br/>")

    sections = []
    for q in snapshot["questions"]:
        evidence = "".join(f"<li>{text(item)}</li>" for item in q.get("evidence", []))
        sections.append(f"""<h2>Question {q['position']} <span class='score'> &nbsp; | &nbsp; {q['score']:.1f} / 10</span></h2>
        <p class='question'>{text(q['question'])}</p><h3>Candidate answer</h3><p>{text(q['answer'])}</p>
        <h3>Evaluation feedback</h3><p>{text(q['feedback'])}</p>{'<ul>' + evidence + '</ul>' if evidence else ''}
        <p class='meta'>Question: {text(q.get('question_id', ''))}<br/>
        Evaluation: {text(q.get('evaluation_id', ''))} | Evaluated: {text(q.get('evaluated_at', ''))}<br/>
        Model: {text(q.get('model', snapshot['model']))} | Rubric: {text(q.get('rubric_version', snapshot['rubric_version']))}</p>""")
    evaluator = snapshot.get("evaluation_mode") or evaluation_mode(snapshot["mode"], snapshot["model"])
    evaluator_label = {"local": "Local AI", "demo": "Simulated evaluation", "live": "Live evaluation"}[evaluator]
    ats_label = "Simulated" if snapshot["mode"] == "demo" else "Live"
    markup = f"""<p class='brand'>RECRUITMENT COPILOT / INTERVIEW REPORT</p>
    <h1>{text(snapshot['candidate'], 15)}</h1><p class='role'>{text(snapshot['role'], 26)}</p>
    <div class='summary'><p class='total'>{snapshot['final_score']:.1f} / 10</p>
    <p><b>AI recommendation: {text(snapshot['recommendation'])}</b></p>
    <p>{snapshot['questions_answered']} of {snapshot['total_questions']} questions evaluated</p></div>
    <p class='meta'>Generated: {text(snapshot['generated_at'])}<br/>Report: {text(snapshot['report_id'])}<br/>
    Session: {text(snapshot['session_id'])} | Candidate reference: {text(snapshot.get('candidate_id', ''))}<br/>
    Raw score average: {text(snapshot.get('raw_average', snapshot['final_score']))}<br/>
    Evaluation: {evaluator_label} | ATS mode: {ats_label}<br/>
    Model: {text(snapshot['model'])} | Rubric: {text(snapshot['rubric_version'])}</p>
    <p class='rule'>The mean is rounded to one decimal. A result above {snapshot['threshold']} is Selected. A result of {snapshot['threshold']} or lower is Rejected. A reviewer should check the answers and feedback before making a hiring decision.</p>"""
    css = """body {margin: 0; font-family: sans-serif; font-size: 10pt; color: #0F172A; line-height: 1.4;}
    h1 {font-size: 26pt; margin: 12pt 0 3pt;} h2 {font-size: 15pt; color: #0F766E; margin: 7pt 0 9pt;}
    h3 {font-size: 10pt; margin: 8pt 0 3pt; page-break-after: avoid;} p {margin: 4pt 0 8pt;}
    .brand {font-size: 9pt; letter-spacing: 1pt; color: #2563EB;} .role {font-size: 15pt; color: #475569;}
    .summary {background: #F5F7FB; padding: 12pt; margin-top: 12pt;} .total {font-size: 26pt; color: #2563EB;}
    .meta,.rule {font-size: 9pt; color: #475569;} .question {font-weight: bold;} .score {font-size: 11pt;}
    li {margin-bottom: 3pt;} ul {margin: 5pt 0 8pt;}"""
    output = BytesIO()
    writer = fitz.DocumentWriter(output)
    media = fitz.paper_rect("a4")
    full = fitz.Rect(48, 45, media.width - 48, media.height - 48)
    device = writer.begin_page(media)
    top = full.y0
    for block in (markup, *sections):
        story = fitz.Story(html=block, user_css=css)
        # Keep a normal question with its answer and scoring evidence. Only a
        # section longer than a page may continue onto the next one.
        if top >= full.y1 or (top > full.y0 and story.place(
                fitz.Rect(full.x0, top, full.x1, full.y1))[0]):
            writer.end_page()
            device = writer.begin_page(media)
            top = full.y0
        while True:
            more, filled = story.place(fitz.Rect(full.x0, top, full.x1, full.y1))
            story.draw(device)
            if not more:
                top = filled[3] + 12
                break
            writer.end_page()
            device = writer.begin_page(media)
            top = full.y0
    writer.end_page()
    writer.close()
    with fitz.open(stream=output.getvalue(), filetype="pdf") as document:
        for i, page in enumerate(document):
            if i:
                page.insert_text((48, 28), "RECRUITMENT COPILOT  /  INTERVIEW EVIDENCE", fontsize=8,
                                 color=(.14, .35, .72))
            page.draw_line((48, media.height - 38), (media.width - 48, media.height - 38),
                           color=(.84, .88, .92), width=.65)
            page.insert_text((48, media.height - 24), f"Confidential interview evidence | Page {i + 1} of {len(document)}", fontsize=8, color=(.28, .33, .41))
        document.set_metadata({"title": f"Interview report - {snapshot['candidate']}", "author": "Recruitment Copilot"})
        return document.tobytes(deflate=True, garbage=4)
