"""Experience description and total-year extraction."""

import re

from app.services.extraction.sections import extract_sections, normalize_lines, section_text

YEARS_PATTERN = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s*(?:professional\s+)?experience\b|\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def extract_experience_years(text: str) -> int | None:
    """Return the highest explicit years-of-experience value, when present."""
    values = []
    for match in YEARS_PATTERN.finditer(text):
        value = next((group for group in match.groups() if group), None)
        if value:
            years = int(value)
            if years <= 60:
                values.append(years)
    return max(values) if values else None


def extract_experience_text(text: str) -> str:
    """Return the experience section, or lines with common employment cues."""
    sections = extract_sections(text)
    experience = section_text(sections["experience"][:20])
    if experience:
        return experience
    cues = re.compile(r"\b(?:engineer|developer|manager|analyst|intern|consultant|worked|employed|present)\b", re.I)
    return " ".join(line for line in normalize_lines(text) if cues.search(line))[:3000]
