"""Corrupt image bytes must be a clean 422, never a 500 (smoke-found)."""
import pytest
from fastapi import HTTPException

from app.services.image_processor import preprocess_page_image


def test_corrupt_png_raises_422():
    with pytest.raises(HTTPException) as exc:
        preprocess_page_image(b"\x89PNG\r\n\x1a\n" + b"not-a-real-png" * 10)
    assert exc.value.status_code == 422
    assert exc.value.detail["error"] == "invalid_image"


def test_garbage_bytes_raise_422():
    with pytest.raises(HTTPException) as exc:
        preprocess_page_image(b"hello world, not an image")
    assert exc.value.status_code == 422


def test_corrupt_pdf_raises_422():
    from app.services.pdf_processor import render_pdf_pages

    with pytest.raises(HTTPException) as exc:
        render_pdf_pages(b"%PDF-1.4 not really a pdf")
    assert exc.value.status_code == 422
