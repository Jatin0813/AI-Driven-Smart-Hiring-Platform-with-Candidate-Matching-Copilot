# Milestone 1 Parser and Database Process

## What happens to an uploaded resume

1. The Streamlit page accepts a PDF or DOCX file up to 10 MB.
2. The FastAPI upload route validates the file extension, size, and readable content.
3. The PDF reader tries PyMuPDF first and pdfplumber second. The DOCX reader reads paragraphs, tables, headers, and footers.
4. The extracted text is divided into resume sections. Separate extractors identify contact details, education, experience, skills, projects, and certifications.
5. The API stores the extracted profile and the uploaded file path, then returns the structured profile as JSON.
6. The candidate reviews the result and can submit corrections through the profile update route.

Raw resume text is used in memory for extraction and is not saved in the candidate record. The original upload is saved under `UPLOAD_DIR` with a generated filename.

## Code map

| Part | File | Responsibility |
|---|---|---|
| File upload and API | `app/main.py` | Size/type validation, parsing orchestration, database writes, list/update routes |
| PDF reader | `app/services/parsers/pdf_parser.py` | PyMuPDF with pdfplumber fallback |
| DOCX reader | `app/services/parsers/docx_parser.py` | Paragraph, table, header, and footer text |
| Contact extraction | `app/services/extraction/contact_extractor.py` | Email, phone, and optional spaCy PERSON detection |
| Skills extraction | `app/services/extraction/skill_extractor.py` | Canonical skill names, aliases, and optional fuzzy matching |
| Education extraction | `app/services/extraction/education_extractor.py` | Education summary and degree/institution/year records |
| Experience extraction | `app/services/extraction/experience_extractor.py` | Experience section and explicit years value |
| Skills list | `app/data/skills.csv` | Expandable skills vocabulary and aliases |
| Database model | `app/models.py` | Candidate ORM model |
| Database session | `app/core/database.py` | SQLAlchemy engine and request-scoped sessions |
| PostgreSQL migrations | `migrations/versions/` | Versioned candidate table and field additions |

## Database setup

### SQLite for a local demo

The checked-in local `.env` points to `sqlite:///./recruitment_copilot.db`. The API creates or updates the local candidate table when it starts. No Docker or WSL is needed.

### PostgreSQL for the milestone database

1. Make sure Docker Desktop is running, or provide another reachable PostgreSQL server.
2. Start the development database with `docker compose up -d db`. The service creates a database named `hiringdb`.
3. Set `DATABASE_URL` in `.env` to `postgresql+psycopg://copilot:copilot@localhost:5432/hiringdb` (use your own values for a shared environment).
4. From the project directory, run `alembic upgrade head` once. This applies the candidate table and profile-field migrations.
5. Start the FastAPI app. It uses SQLAlchemy sessions to read and write candidate profiles.

The Alembic revisions are the schema history for PostgreSQL. The local SQLite auto-upgrade is only a convenient development path.

## API routes

- `POST /api/upload_resume`: upload a multipart PDF/DOCX and return the extracted candidate profile.
- `GET /api/candidates?limit=10`: list recent candidate profiles.
- `PUT /api/candidates/{candidate_id}`: save candidate corrections.
- `GET /health`: confirm the API process is available.
- `/docs`: interactive Swagger API documentation.

## NLP and extraction accuracy

Exact term and alias matching is the default and runs on the current Python 3.15 setup. The initial CSV contains 243 curated skill entries and aliases; the mentor guide recommends growing the ontology to 500 or more entries. RapidFuzz adds conservative typo matching inside an explicit Skills section. If the optional spaCy model is installed, name extraction checks PERSON entities in the resume header; otherwise it uses a header heuristic. spaCy 3.8 is not currently installable as a supported release on Python 3.15, so `requirements-nlp.txt` skips it there. On a supported Python version, install the optional requirements and `en_core_web_sm` model.

The mentor's 95% target must be measured on a labeled, diverse resume set. For every resume, label the expected name, email, phone, skills, education, and experience, run the parser, and calculate field-level exact-match accuracy as `correct extracted fields / total labeled fields`. Do not report 95% until the measured set reaches it. Scanned image-only PDFs need OCR, which is not included in this milestone implementation.
