"""Non-destructive PDF page rendering with PyMuPDF preserving page numbers."""

from dataclasses import dataclass

import pymupdf as fitz
from fastapi import HTTPException


@dataclass(frozen=True)
class RenderedPdfPage:
    """Single PDF page rendered to PNG bytes alongside its 1-based page index."""

    page_number: int
    png_bytes: bytes


def render_pdf_pages(pdf_bytes: bytes, zoom: float = 2.0) -> list[RenderedPdfPage]:
    """Render each page of a validated PDF into PNG bytes while preserving page numbers."""
    pages: list[RenderedPdfPage] = []
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:  # corrupt/truncated PDF is a client error
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_pdf", "message": "The uploaded PDF could not be read. Please upload a clear PDF or image."},
        ) from exc
    try:
        for index in range(len(doc)):
            page = doc.load_page(index)
            rect = page.rect
            # Keep extreme page sizes within sensible pixel bounds for Vision AI
            effective_zoom = zoom
            max_side = max(rect.width, rect.height)
            if max_side * effective_zoom > 2400:
                effective_zoom = max(1.0, 2400.0 / max_side)

            pix = page.get_pixmap(matrix=fitz.Matrix(effective_zoom, effective_zoom), alpha=False)
            pages.append(
                RenderedPdfPage(
                    page_number=index + 1,
                    png_bytes=pix.tobytes("png"),
                )
            )
    finally:
        doc.close()

    return pages
