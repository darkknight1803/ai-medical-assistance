"""Non-destructive image orientation correction and visual quality assessment."""

import io
from dataclasses import dataclass

import cv2
import numpy as np
from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.schemas.document import QualityMetrics


@dataclass(frozen=True)
class ProcessedPageImage:
    """Prepared visual page ready for Vision AI plus computed quality telemetry."""

    page_number: int
    png_bytes: bytes
    quality: QualityMetrics
    vision_bytes: bytes | None = None
    mime_type: str = "image/png"


def preprocess_page_image(image_bytes: bytes, page_number: int = 1) -> ProcessedPageImage:
    """
    Normalize EXIF orientation and inspect blur/lighting without destructive
    binarization so faint handwriting strokes remain intact.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as raw_img:
            exif = raw_img.getexif()
            orientation_tag = exif.get(274, 1) if exif else 1
            rotation_map = {3: 180, 6: 90, 8: 270}
            rotation_applied = rotation_map.get(orientation_tag, 0)

            oriented = ImageOps.exif_transpose(raw_img)
            if oriented.mode not in ("RGB", "L"):
                oriented = oriented.convert("RGB")
            elif oriented.mode == "L":
                oriented = oriented.convert("RGB")

            width, height = oriented.size
            buf = io.BytesIO()
            oriented.save(buf, format="PNG")
            clean_png = buf.getvalue()
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        # Corrupt/truncated image bytes are a client error, never a 500.
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_image", "message": "The uploaded image could not be read. Please upload a clear JPG, PNG or PDF."},
        ) from exc

    # Decode into OpenCV for blur & brightness measurements
    arr = np.frombuffer(clean_png, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))

    warnings: list[str] = []
    if blur_score < 45.0:
        status_label = "blurry"
        warnings.append("Image appears blurry; handwritten words may require manual verification.")
    elif blur_score < 95.0:
        status_label = "slightly_blurry"
        warnings.append("Image sharpness is moderate; verify small numbers and units.")
    else:
        status_label = "clear"

    if brightness < 60.0:
        if status_label == "clear":
            status_label = "low_light"
        warnings.append("Document lighting is dark; retaking in brighter light improves readability.")
    elif brightness > 245.0:
        warnings.append("Document appears overexposed; faint ink strokes may be harder to read.")

    if min(width, height) < 400:
        warnings.append("Low image resolution detected (<400px).")

    blur_factor = min(1.0, blur_score / 120.0)
    bright_factor = 1.0 if 65.0 <= brightness <= 240.0 else 0.72
    res_factor = min(1.0, min(width, height) / 600.0)
    quality_score = round(
        max(0.25, min(0.99, 0.55 * blur_factor + 0.25 * bright_factor + 0.20 * res_factor)),
        2,
    )

    return ProcessedPageImage(
        page_number=page_number,
        png_bytes=clean_png,
        quality=QualityMetrics(
            status=status_label,
            blur_score=round(blur_score, 2),
            quality_score=quality_score,
            brightness=round(brightness, 2),
            width=width,
            height=height,
            rotation_applied=rotation_applied,
            warnings=warnings,
        ),
    )
