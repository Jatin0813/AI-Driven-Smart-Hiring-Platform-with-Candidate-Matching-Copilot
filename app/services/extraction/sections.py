"""Resume section identification and text cleanup."""

import re


SECTION_LABELS = {
    "summary": {"summary", "profile", "professional summary", "career objective", "objective"},
    "experience": {"experience", "work experience", "work history", "employment", "professional experience"},
    "education": {"education", "academic background", "qualifications", "academic qualifications"},
    "skills": {"skills", "technical skills", "core competencies", "competencies", "key skills"},
    "projects": {"projects", "selected projects", "personal projects", "academic projects"},
    "certifications": {"certifications", "certificates", "licenses", "licenses and certifications"},
}
_LABEL_TO_SECTION = {label: key for key, labels in SECTION_LABELS.items() for label in labels}
_INLINE_HEADING = re.compile(
    r"^(?P<label>" + "|".join(map(re.escape, sorted(_LABEL_TO_SECTION))) +
    r")\s*(?:[:：|–—]|\s-\s)\s*(?P<value>.*)$", re.IGNORECASE,
)


def normalize_lines(text: str) -> list[str]:
    """Normalize extracted text while retaining one resume line per item."""
    return [
        clean
        for raw in text.replace("\r", "\n").splitlines()
        if (clean := re.sub(r"\s+", " ", raw).strip(" \t•|\u2022-"))
    ]


def extract_sections(text: str) -> dict[str, list[str]]:
    """Group text under recognized headings; headings end the prior section."""
    sections = {key: [] for key in SECTION_LABELS}
    active: str | None = None
    for line in normalize_lines(text):
        inline = _INLINE_HEADING.match(line)
        if inline:
            active = _LABEL_TO_SECTION[inline["label"].lower()]
            value = inline["value"].strip(" \t|•")
            if value:
                sections[active].append(value)
        elif line.lower() in _LABEL_TO_SECTION:
            active = _LABEL_TO_SECTION[line.lower()]
        elif active:
            sections[active].append(line)
    return sections


def section_text(lines: list[str]) -> str:
    """Join section lines into readable profile text."""
    return " ".join(lines).strip()
