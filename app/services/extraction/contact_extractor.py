"""Candidate contact and name extraction."""

import re
from functools import lru_cache

from app.services.extraction.sections import normalize_lines

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
INDIAN_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?91[\s.-]?)?[6-9]\d{9}(?!\d)")
GENERAL_PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d .()/-]{7,}\d(?!\w)")


@lru_cache(maxsize=1)
def _load_ner_model():
    """Load spaCy's small English model when the optional model is installed."""
    try:
        import spacy

        return spacy.load("en_core_web_sm")
    except (ImportError, OSError):
        return None


def extract_email(text: str) -> str:
    """Return the first email address found, or an empty string."""
    match = EMAIL_PATTERN.search(text)
    return match.group(0) if match else ""


def extract_phone(text: str) -> str:
    """Prefer an Indian mobile pattern, then fall back to an international number."""
    match = INDIAN_PHONE_PATTERN.search(text)
    if not match:
        match = GENERAL_PHONE_PATTERN.search(text)
    return re.sub(r"\s+", " ", match.group(0)).strip() if match else ""


def extract_name(text: str) -> str:
    """Use spaCy PERSON entities when available, with a conservative header fallback."""
    lines = normalize_lines(text)
    header = lines[:12]
    model = _load_ner_model()
    if model:
        document = model(text[:4000])
        header_text = " ".join(header[:6]).lower()
        for entity in document.ents:
            if entity.label_ == "PERSON" and entity.text.lower() in header_text:
                candidate = entity.text.strip()
                if 1 < len(candidate.split()) <= 5 and not re.search(r"\d|@", candidate):
                    return candidate

    for line in header:
        words = line.split()
        lower = line.lower()
        if (1 <= len(words) <= 5 and len(line) < 60 and "@" not in line
                and not re.search(r"\d|https?://", line)
                and not any(term in lower for term in ("resume", "curriculum vitae", "linkedin", "github", "phone", "email"))):
            return line
    return ""
