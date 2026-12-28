"""Explainable skill/experience comparison and interview question suggestions."""

import re
from functools import lru_cache
from math import sqrt

from app.core.config import settings
from app.services.extraction.skill_extractor import load_skill_ontology
from app.models import Candidate, Job

COURSES = {
    "python": "Python fundamentals and data structures",
    "sql": "SQL querying and relational database practice",
    "machine learning": "Supervised learning and model evaluation",
    "aws": "AWS Cloud Practitioner learning path",
    "docker": "Docker containers and image-building basics",
    "kubernetes": "Kubernetes fundamentals and deployment practice",
    "communication": "Structured communication and presentation practice",
    "react": "React components, hooks, and application state",
    "java": "Java fundamentals and object-oriented programming",
}


@lru_cache(maxsize=1)
def skill_names():
    return {name.casefold(): skill for skill, aliases in load_skill_ontology()
            for name in (skill, *aliases)}


@lru_cache(maxsize=1)
def embedding_model(path):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(path, local_files_only=True)


def similarity(candidate, job, skills, requirements):
    if settings.match_embedding_model:
        profile_text = " ".join([*skills, candidate.education or "", candidate.experience or "",
                                 str(candidate.experience_years or "")])
        job_text = " ".join([job.title, job.description, *requirements, str(job.min_experience or "")])
        vectors = embedding_model(settings.match_embedding_model).encode(
            [profile_text, job_text], normalize_embeddings=True)
        return max(0, min(100, float(vectors[0] @ vectors[1]) * 100)), "Sentence embeddings"
    left, right = set(map(str.casefold, skills)), set(map(str.casefold, requirements))
    cosine = len(left & right) / sqrt(len(left) * len(right)) if left and right else 0
    return cosine * 100, "Local skill-vector similarity"


def normalize_skills(values: list[str] | None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        cleaned = " ".join(str(value).strip().split())
        cleaned = skill_names().get(cleaned.casefold(), cleaned)
        key = cleaned.casefold()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def compare_candidate(candidate: Candidate, job: Job) -> dict:
    profile = candidate.profile_json or {}
    candidate_skills = normalize_skills(profile.get("skills") or [
        item.strip() for item in (candidate.skills or "").split(",") if item.strip()
    ])
    candidate_index = {skill.casefold(): skill for skill in candidate_skills}
    required = normalize_skills(job.required_skills or [])
    preferred = normalize_skills(job.preferred_skills or [])
    matched = [candidate_index[s.casefold()] for s in required if s.casefold() in candidate_index]
    missing = [s for s in required if s.casefold() not in candidate_index]
    preferred_matched = [candidate_index[s.casefold()] for s in preferred if s.casefold() in candidate_index]

    years = profile.get("experience_years", candidate.experience_years)
    semantic, method = similarity(candidate, job, candidate_skills, required + preferred)
    education = profile.get("education") or candidate.education or ""
    degree_found = bool(re.search(r"\b(?:[bm]\.?\s*tech|m\.?c\.?a|ph\.?d)\b", education, re.I))
    scores = {
        "Required skills": (100 * len(matched) / len(required) if required else 0, 40),
        method: (semantic, 30),
        "Experience": (min(100, 100 * (years or 0) / job.min_experience) if job.min_experience else 100, 20),
        "Education": (100 if degree_found else 50, 10),
    }
    precise = round(sum(value * weight / 100 for value, weight in scores.values()), 2)
    score = round(precise)
    components = {"weighted_score": precise, "components": [
        {"Criterion": label, "Score (%)": round(value, 2), "Weight (%)": weight}
        for label, (value, weight) in scores.items()
    ], "preferred_skills_found": preferred_matched}

    suggestions = [COURSES.get(skill.casefold(), f"Build and document a practical project using {skill}") for skill in missing]
    if job.min_experience is not None and years is None:
        suggestions.append("Review the candidate's experience history; the resume parser could not determine years.")
    return {
        "score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "preferred_matched": preferred_matched,
        "experience_years": years,
        "explanation": components,
        "suggestions": suggestions,
        "method": "Weighted comparison for human review.",
        "human_review_required": True,
    }


def suggest_questions(job: Job | None, candidate: Candidate | None, count: int) -> list[dict[str, str]]:
    skills = normalize_skills((job.required_skills or []) if job else [])
    profile = (candidate.profile_json or {}) if candidate else {}
    candidate_skills = {s.casefold() for s in (profile.get("skills") or [])}
    missing = [skill for skill in skills if skill.casefold() not in candidate_skills]
    questions: list[dict[str, str]] = []
    for skill in (skills[:count] if skills else []):
        questions.append({
            "category": "Technical",
            "question": f"Describe a project where you used {skill}. What problem did you solve, what decisions did you make, and what was the outcome?",
        })
    if candidate and missing and len(questions) < count:
        for skill in missing:
            questions.append({"category": "Technical", "question": f"How would you approach learning and applying {skill} to a real project?"})
            if len(questions) >= count:
                break
    base = [
        ("Behavioral", "Tell me about a difficult problem you solved. How did you break it down and check the result?"),
        ("Communication", "Explain a technical decision you made to someone outside your field."),
        ("Situational", "If you discovered a mistake shortly before a deadline, what would you do?"),
        ("Behavioral", "Describe feedback you received and how you used it."),
        ("Situational", "How do you decide what to do first when several tasks are urgent?"),
    ]
    for category, question in base:
        if len(questions) >= count:
            break
        questions.append({"category": category, "question": question})
    return questions[:count]
