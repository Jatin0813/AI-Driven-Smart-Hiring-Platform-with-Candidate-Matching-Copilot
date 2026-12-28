"""Regression checks for DOCX layout order and single-line resume fields."""

from io import BytesIO

from docx import Document

from app.services.extraction.sections import extract_sections
from app.services.parsers.docx_parser import extract_docx_text
from app.services.resume_parser import parse_candidate_profile


def _text(document):
    data = BytesIO()
    document.save(data)
    return extract_docx_text(data.getvalue())


def test_docx_contact_table_stays_between_the_correct_paragraphs():
    doc = Document()
    doc.add_heading("Morgan Gray", level=1)
    row = doc.add_table(rows=1, cols=2).rows[0]
    row.cells[0].text = "morgan@example.test"
    row.cells[1].text = "202-555-0101"
    doc.add_paragraph("Projects")
    doc.add_paragraph("Booking calendar")
    text = _text(doc)
    assert text.splitlines() == [
        "Morgan Gray", "morgan@example.test | 202-555-0101", "Projects", "Booking calendar",
    ]
    parsed = parse_candidate_profile(text)
    assert parsed.email == "morgan@example.test"
    assert parsed.phone == "202-555-0101"
    assert parsed.projects == ["Booking calendar"]


def test_merged_table_rows_and_nested_content_preserve_section_boundaries():
    doc = Document()
    doc.add_paragraph("Alex Singh")
    table = doc.add_table(rows=3, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Education"
    table.cell(1, 0).text = "Bachelor of Science"
    table.cell(1, 1).text = "Example College"
    table.cell(2, 0).text = "Technical Skills"
    nested = table.cell(2, 1).add_table(rows=1, cols=2)
    nested.cell(0, 0).text = "SQL"
    nested.cell(0, 1).text = "Python"
    doc.add_paragraph("Projects")
    doc.add_paragraph("Order tracking")
    text = _text(doc)
    assert text.count("Education") == 1
    assert extract_sections(text)["education"] == ["Bachelor of Science | Example College"]
    assert extract_sections(text)["skills"] == ["SQL | Python"]
    assert extract_sections(text)["projects"] == ["Order tracking"]


def test_inline_headings_and_continuations_with_punctuation_inside_values():
    sections = extract_sections(
        "ACADEMIC BACKGROUND: BSc, Example College\n"
        "Experience - 2 years building tools\n"
        "Projects：Services: routing and search\n"
        "Education portal for students\n"
        "Key skills | SQL | Python\n"
        "Certificates — Data foundations\n"
        "Professional Summary:\n"
        "I teach skills: writing and facilitation."
    )
    assert sections["education"] == ["BSc, Example College"]
    assert sections["experience"] == ["2 years building tools"]
    assert sections["projects"] == ["Services: routing and search", "Education portal for students"]
    assert sections["skills"] == ["SQL | Python"]
    assert sections["certifications"] == ["Data foundations"]
    assert sections["summary"] == ["I teach skills: writing and facilitation."]


def test_multiline_columns_and_header_footer_text_survive():
    doc = Document()
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Projects\nTeam dashboard"
    table.cell(0, 1).text = "Skills\nExcel"
    doc.sections[0].header.paragraphs[0].text = "morgan@example.test"
    doc.sections[0].footer.paragraphs[0].text = "202-555-0101"
    text = _text(doc)
    assert extract_sections(text)["projects"] == ["Team dashboard"]
    assert "morgan@example.test" in text and "202-555-0101" in text
