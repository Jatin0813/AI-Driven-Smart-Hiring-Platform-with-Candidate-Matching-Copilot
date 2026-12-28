"""Field-presence checks that help candidates review heuristic resume parsing."""

from app.schemas import CandidateProfile

REQUIRED_REVIEW_FIELDS = ("name", "email", "phone", "education", "experience", "skills")


def build_extraction_report(profile: CandidateProfile, source_text: str) -> dict:
    values = {
        "name": profile.name,
        "email": profile.email,
        "phone": profile.phone,
        "education": profile.education,
        "experience": profile.experience,
        "skills": profile.skills,
    }
    checks = {field: bool(value) for field, value in values.items()}
    missing = [field for field, found in checks.items() if not found]
    warnings = [f"We did not find {field.replace('_', ' ')}. Review and add it if needed." for field in missing]
    if len(source_text.strip()) < 150:
        warnings.append("The document contains little selectable text. A scanned resume may need OCR.")
    return {
        "checks": checks,
        "fields_found": sum(checks.values()),
        "fields_checked": len(checks),
        "fields_missing": missing,
        "warnings": warnings,
        "manual_review_recommended": bool(missing or len(source_text.strip()) < 150),
        "metric_note": "Field completeness describes which values were found; it is not an accuracy percentage.",
    }
