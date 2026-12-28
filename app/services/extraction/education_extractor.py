"""Education section extraction and degree detection."""

import re

from app.services.extraction.sections import extract_sections, normalize_lines, section_text
from app.schemas import EducationEntry

DEGREE_PATTERN = re.compile(
    r"\b(?:B\.?\s?Tech|M\.?\s?Tech|B\.?\s?E\.?|M\.?\s?E\.?|B\.?\s?Sc\.?|M\.?\s?Sc\.?|"
    r"BCA|MCA|MBA|Ph\.?D\.?|Bachelor(?:'s)?|Master(?:'s)?|Diploma|Associate(?:'s)?)\b",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"\b(?:19|20)\d{2}(?:\s*[-–]\s*(?:(?:19|20)?\d{2}|present|current))?\b", re.IGNORECASE)
INSTITUTION_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z&.'-]*(?:\s+[A-Z][A-Za-z&.'-]*){0,6}\s+(?:University|College|Institute|School))\b",
    re.IGNORECASE,
)


def extract_education(text: str) -> str:
    """Return education section text, or likely education lines if unheaded."""
    sections = extract_sections(text)
    education = section_text(sections["education"])
    if education:
        return education
    candidates = [line for line in normalize_lines(text) if DEGREE_PATTERN.search(line)]
    return " ".join(candidates[:10])


def extract_education_details(text: str) -> list[EducationEntry]:
    """Build degree, institution, and year records from education lines."""
    sections = extract_sections(text)
    lines = sections["education"] or [line for line in normalize_lines(text) if DEGREE_PATTERN.search(line)]
    entries: list[EducationEntry] = []
    for line in lines:
        degree = DEGREE_PATTERN.search(line)
        if not degree:
            continue
        institution = INSTITUTION_PATTERN.search(line)
        year = YEAR_PATTERN.search(line)
        entry = EducationEntry(
            degree=degree.group(0).strip(),
            institution=institution.group(0).strip() if institution else "",
            year=year.group(0).strip() if year else "",
        )
        if entry.model_dump() not in [item.model_dump() for item in entries]:
            entries.append(entry)
    return entries[:10]
