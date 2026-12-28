"""Isolated public demo. No account, upload, mail, or production application routes."""

from contextlib import asynccontextmanager
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from scripts.export_showcase import PEOPLE, showcase


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Build and serialize once, using the exporter's temporary, in-memory database.
    app.state.snapshot = JSONResponse(showcase()).body
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
WEB = Path(__file__).resolve().parents[1] / "web" / "out"
PARSER_LOCK = Lock()
SAMPLES = {str(i): row for i, row in enumerate(PEOPLE[:12], start=1)}


@app.middleware("http")
async def public_only(request: Request, call_next):
    if request.method not in {"GET", "HEAD"}:
        response = Response(status_code=405, headers={"Allow": "GET, HEAD"})
    elif request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers:
        response = Response(status_code=400)
    else:
        response = await call_next(request)
    response.headers.update({
        "Permissions-Policy": "microphone=(), camera=(), geolocation=()",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'none'; connect-src 'self'",
        "Cache-Control": ("public, max-age=31536000, immutable"
                          if request.url.path.startswith("/_next/static/") and response.status_code == 200
                          else "no-store"),
    })
    return response


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return {"status": "ok"}


@app.get("/runtime-config.json")
async def runtime_config():
    return {"demo": True, "showcase": True, "publicDemo": True}


@app.get("/showcase.json")
async def snapshot():
    return Response(app.state.snapshot, media_type="application/json")


def _document(lines: list[str], format: str) -> bytes:
    if format == "docx":
        from docx import Document
        document = Document()
        for line in lines:
            document.add_paragraph(line)
        stream = BytesIO()
        document.save(stream)
        return stream.getvalue()

    import pymupdf
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for i, line in enumerate(lines):
            page.insert_text((42, 64 + 22 * i), line, fontsize=11)
        return pdf.tobytes()


@lru_cache(maxsize=24)
def _parse(candidate_id: str, format: str) -> dict:
    from app.services.resume_parser import extract_resume_text, parse_candidate_profile

    name, skills, education, years = SAMPLES[candidate_id]
    lines = [name, f"candidate{candidate_id}@copilot.example", "Education", education,
             "Experience", f"{years} year{'s' if years != 1 else ''} of experience",
             "Skills", ", ".join(skills)]
    text = extract_resume_text(_document(lines, format), f"sample.{format}")
    profile = parse_candidate_profile(text)
    return dict(name=profile.name, email=profile.email, education=profile.education,
                experience_years=profile.experience_years, skills=profile.skills, source_lines=lines)


@app.get("/api/demo/resumes/{candidate_id}/{format}")
def sample_resume(candidate_id: str, format: str):
    if candidate_id not in SAMPLES or format not in {"pdf", "docx"}:
        raise HTTPException(404, "Unknown resume sample")
    # Serialize first reads because PyMuPDF must not be called concurrently.
    with PARSER_LOCK:
        return _parse(candidate_id, format)


if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True))
