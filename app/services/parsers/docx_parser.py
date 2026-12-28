"""DOCX text extraction, including tables and headers."""

from io import BytesIO


def _ordered_lines(container):
    """Read blocks in layout order, including tables inside header and body cells."""
    from docx.table import Table

    for block in container.iter_inner_content():
        if not isinstance(block, Table):
            if block.text.strip():
                yield block.text
            continue
        seen_cells = set()
        for row in block.rows:
            parts = []
            for cell in row.cells:
                # Word repeats the same XML cell for each position of a merged cell.
                if cell._tc in seen_cells:
                    continue
                seen_cells.add(cell._tc)
                content = "\n".join(_ordered_lines(cell)).strip()
                if content:
                    parts.append(content)
            if parts:
                # Keep compact label/value rows readable while separating multi-line columns.
                delimiter = "\n" if any("\n" in cell for cell in parts) else " | "
                yield delimiter.join(parts)


def extract_docx_text(data: bytes) -> str:
    """Extract text from DOCX paragraphs, tables, and section headers/footers."""
    from docx import Document

    document = Document(BytesIO(data))
    pieces = list(_ordered_lines(document))
    for index, section in enumerate(document.sections):
        for part in (section.header, section.footer):
            if index and part.is_linked_to_previous:
                continue
            pieces.extend(_ordered_lines(part))
    return "\n".join(pieces)
