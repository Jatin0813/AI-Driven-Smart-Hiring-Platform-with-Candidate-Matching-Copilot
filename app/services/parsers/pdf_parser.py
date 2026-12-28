"""PDF text extraction with a second reader as fallback."""

from io import BytesIO


def extract_pdf_text(data: bytes) -> str:
    """Extract text from a PDF byte stream using PyMuPDF, then pdfplumber."""
    try:
        import pymupdf as fitz

        with fitz.open(stream=data, filetype="pdf") as document:
            text = "\n".join(page.get_text() for page in document)
        if text.strip():
            return text
    except Exception:
        # pdfplumber can still read some files PyMuPDF cannot.
        pass

    import pdfplumber

    with pdfplumber.open(BytesIO(data)) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages)
