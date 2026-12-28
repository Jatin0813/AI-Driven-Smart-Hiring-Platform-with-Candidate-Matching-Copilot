"""Resume ingestion orchestration and candidate profile assembly."""

from pathlib import Path

from app.schemas import CandidateProfile
from app.services.extraction.contact_extractor import extract_email, extract_name, extract_phone
from app.services.extraction.education_extractor import extract_education, extract_education_details
from app.services.extraction.experience_extractor import extract_experience_text, extract_experience_years
from app.services.extraction.sections import extract_sections
from app.services.extraction.skill_extractor import extract_skills
from app.services.parsers.docx_parser import extract_docx_text
from app.services.parsers.pdf_parser import extract_pdf_text


def extract_resume_text(data: bytes, filename: str) -> str:
    """Extract text from a PDF or DOCX byte stream."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return extract_pdf_text(data)
    if suffix == ".docx":
        return extract_docx_text(data)
    raise ValueError("Only PDF and DOCX resumes are supported.")


def parse_candidate_profile(text: str) -> CandidateProfile:
    """Extract contact, education, experience, skills, project, and certificate fields."""
    sections = extract_sections(text)
    return CandidateProfile(
        name=extract_name(text),
        email=extract_email(text),
        phone=extract_phone(text),
        education=extract_education(text),
        education_details=extract_education_details(text),
        experience=extract_experience_text(text),
        experience_years=extract_experience_years(text),
        skills=extract_skills(text, "\n".join(sections["skills"])),
        projects=sections["projects"][:20],
        certifications=sections["certifications"][:20],
    )
