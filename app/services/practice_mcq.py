"""Offline multiple-choice practice. Answer keys never travel with new questions."""

import re
from secrets import SystemRandom

from app.services.practice_bank import BANK

# An immutable bank ID in the existing category column keeps old attempts readable
# without changing the database schema. Use a fresh ID when changing an answer.
PREFIX = "mcq:v1:"


def suggest_mcqs(job, candidate, count: int) -> list[dict]:
    profile = candidate.profile_json or {} if candidate else {}
    skills = profile.get("skills") or []
    role = [job.title, *(job.required_skills or [])] if job else []

    def matches(keywords, values):
        return any(re.search(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", str(value), re.I)
                   for keyword in keywords for value in values)

    def priority(key):
        tags = BANK[key][0]
        if tags and matches(tags, role):
            return 0
        if tags and matches(tags, skills):
            return 1
        return 2 if not tags else 3

    rng = SystemRandom()
    keys = list(BANK)
    rng.shuffle(keys)
    keys.sort(key=priority)
    chosen = keys[:count]
    rng.shuffle(chosen)
    questions = []
    for key in chosen:
        _, prompt, correct, distractors, _ = BANK[key]
        options = [correct, *distractors]
        rng.shuffle(options)
        questions.append({"category": PREFIX + key, "question": prompt, "options": options})
    return questions


def grade_choice(category: str, answer: str) -> dict:
    """Resolve only the answer from the server-side record, never a client score."""
    entry = BANK.get(category.removeprefix(PREFIX)) if category.startswith(PREFIX) else None
    if entry is None:
        return {}
    _, _, correct, distractors, explanation = entry
    if answer not in (correct, *distractors):
        raise ValueError("Select one of the four options for this question.")
    return {"is_correct": answer == correct, "correct_answer": correct, "explanation": explanation}
