"""Skill ontology loading and alias-aware extraction."""

import csv
import re
from functools import lru_cache
from pathlib import Path

SKILLS_CSV = Path(__file__).resolve().parents[2] / "data" / "skills.csv"

try:
    from rapidfuzz import fuzz
except ImportError:  # Exact and alias matching still works without this optional import.
    fuzz = None


@lru_cache(maxsize=1)
def load_skill_ontology() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Load canonical skills and aliases from the project CSV."""
    with SKILLS_CSV.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        return tuple(
            (row["skill"].strip(), tuple(alias.strip() for alias in row["aliases"].split("|") if alias.strip()))
            for row in rows if row.get("skill", "").strip()
        )


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """Match aliases with flexible spaces/hyphens and safe word boundaries."""
    parts = re.split(r"[\s-]+", alias.strip())
    body = r"[\s-]*".join(re.escape(part) for part in parts if part)
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.IGNORECASE)


def _normalized(value: str) -> str:
    """Normalize a phrase for spelling-tolerant comparisons."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _skill_section_phrases(text: str) -> set[str]:
    """Build short contiguous phrases from the resume's explicit skills section."""
    phrases: set[str] = set()
    for line in text.splitlines():
        tokens = re.findall(r"[A-Za-z0-9+#.]+", line)
        for start in range(len(tokens)):
            for width in range(1, min(5, len(tokens) - start + 1)):
                phrase = _normalized(" ".join(tokens[start:start + width]))
                if len(phrase) >= 5:
                    phrases.add(phrase)
    return phrases


def extract_skills(text: str, skills_section: str = "") -> list[str]:
    """Return canonical skills using exact aliases and conservative fuzzy matching."""
    found: list[str] = []
    phrases = _skill_section_phrases(skills_section) if skills_section and fuzz else set()
    for skill, aliases in load_skill_ontology():
        names = (skill, *aliases)
        exact = any(_alias_pattern(alias).search(text) for alias in names)
        fuzzy = False
        if not exact and phrases:
            for alias in names:
                target = _normalized(alias)
                if len(target) < 7:
                    continue
                threshold = 92 if len(target) >= 12 else 94
                if any(
                    abs(len(phrase) - len(target)) <= max(1, len(target) // 12)
                    and fuzz.ratio(phrase, target) >= threshold
                    for phrase in phrases
                ):
                    fuzzy = True
                    break
        if exact or fuzzy:
            found.append(skill)
    return found
