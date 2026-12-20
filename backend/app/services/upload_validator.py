"""Strict document upload validation using magic-byte signatures, Pillow, and PyMuPDF."""

import io
import uuid
from dataclasses import dataclass

import pymupdf as fitz
from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings

ALLOWED_MIME_BY_SIGNATURE = {
    "pdf": "application/pdf",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True)
class ValidatedUpload:
    """Result of validating an uploaded document payload."""

    document_id: str
    filename: str
    kind: str  # "pdf" | "image"
    detected_mime: str
    raw_bytes: bytes
    page_count: int


def detect_file_signature(data: bytes) -> str | None:
    """Identify supported document type strictly from binary magic bytes."""
    if len(data) < 8:
        return None
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _sanitize_filename(filename: str | None) -> str:
    """Strip directory traversal components from client filename."""
    if not filename:
        return "uploaded_document"
    cleaned = filename.replace("\\", "/").split("/")[-1].strip()
    return cleaned or "uploaded_document"


def validate_upload_bytes(
    data: bytes,
    filename: str | None,
    declared_mime: str | None,
    settings: Settings,
) -> ValidatedUpload:
    """Validate file size, magic bytes, image dimensions, and PDF integrity."""
    safe_name = _sanitize_filename(filename)

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(data) > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds maximum limit of {settings.max_file_size_mb} MB.",
        )

    sig_type = detect_file_signature(data)
    if sig_type is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported or invalid file signature. Upload JPG, PNG, WEBP, or PDF.",
        )

    detected_mime = ALLOWED_MIME_BY_SIGNATURE[sig_type]

    # Reject deceptive MIME claims (e.g., executable spoofed as PDF/image)
    if declared_mime and declared_mime not in ("application/octet-stream", ""):
        normalized_declared = declared_mime.lower().split(";")[0].strip()
        if normalized_declared == "image/jpg":
            normalized_declared = "image/jpeg"
        if normalized_declared != detected_mime:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content signature does not match declared MIME type.",
            )

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"

    if sig_type == "pdf":
        try:
            pdf_doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Corrupt or unreadable PDF file.",
            ) from exc

        try:
            if pdf_doc.is_encrypted or pdf_doc.needs_pass:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password-protected or encrypted PDFs are not supported.",
                )
            page_count = len(pdf_doc)
            if page_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="PDF contains zero pages.",
                )
            if page_count > settings.max_pdf_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"PDF has {page_count} pages; prototype cap is {settings.max_pdf_pages} pages.",
                )
        finally:
            pdf_doc.close()

        return ValidatedUpload(
            document_id=doc_id,
            filename=safe_name,
            kind="pdf",
            detected_mime=detected_mime,
            raw_bytes=data,
            page_count=page_count,
        )

    # Validate image integrity & pixel bounds
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img_check:
            width, height = img_check.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupt, truncated, or unsafe image file.",
        ) from exc

    if (
        width <= 0
        or height <= 0
        or width > settings.max_image_dimension
        or height > settings.max_image_dimension
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image dimensions ({width}x{height}) are out of supported bounds.",
        )

    return ValidatedUpload(
        document_id=doc_id,
        filename=safe_name,
        kind="image",
        detected_mime=detected_mime,
        raw_bytes=data,
        page_count=1,
    )


_UPLOAD_CHUNK_BYTES = 64 * 1024


async def read_upload_capped(upload, max_bytes: int) -> bytes:
    """Stream an UploadFile in chunks, aborting as soon as the cap is exceeded.

    Never buffers more than ``max_bytes + one chunk`` and stops reading the
    underlying spool once the limit is crossed, so an oversize (or endless)
    upload cannot exhaust memory before validation runs. Raises HTTP 413.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    "File size exceeds maximum limit of "
                    f"{max_bytes // (1024 * 1024)} MB."
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)
