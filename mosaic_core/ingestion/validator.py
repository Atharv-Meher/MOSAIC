"""Untrusted upload validation: MIME, magic bytes, archive rejection, and resource limits."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image

from mosaic_core.config import Settings
from mosaic_core.domain.errors import (
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    ValidationError,
)

ALLOWED_MEDIA_TYPES: dict[str, str] = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "application/pdf": "pdf",
    "text/csv": "csv",
}

ARCHIVE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"PK\x03\x04", "zip archive"),
    (b"PK\x05\x06", "zip archive"),
    (b"\x1f\x8b\x08", "gzip archive"),
    (b"Rar!\x1a\x07", "rar archive"),
    (b"7z\xbc\xaf\x27\x1c", "7z archive"),
)


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    media_type: str
    extension: str
    size_bytes: int
    metadata: dict[str, Any]


def _detect_magic_media_type(data: bytes, declared_media_type: str, filename: str) -> str | None:
    for sig, label in ARCHIVE_SIGNATURES:
        if data.startswith(sig):
            raise UnsupportedMediaTypeError(f"Archives are rejected in MVP ({label})")

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"

    ext = Path(filename).suffix.lower()
    if ext == ".csv" or declared_media_type in ("text/csv", "application/csv", "application/vnd.ms-excel"):
        return "text/csv"
    return None


def validate_upload(
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
    settings: Settings,
) -> ValidatedUpload:
    if not data:
        raise ValidationError("Uploaded file is empty")

    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLargeError(
            f"File exceeds configured limit of {settings.max_upload_mb} MB",
            details={"size_bytes": len(data), "limit_bytes": settings.max_upload_bytes},
        )

    declared = (content_type or "").split(";")[0].strip().lower()
    detected = _detect_magic_media_type(data, declared, filename)
    if detected is None or detected not in ALLOWED_MEDIA_TYPES:
        raise UnsupportedMediaTypeError(
            f"Unsupported file type '{declared or Path(filename).suffix}'. Allowed: PNG, JPEG, WebP, PDF, CSV."
        )

    # Reject mismatched binary magic vs declared image/pdf claim
    if declared in ("image/png", "image/jpeg", "image/webp", "application/pdf") and declared != detected:
        raise UnsupportedMediaTypeError(
            f"Declared media type '{declared}' does not match file signature '{detected}'."
        )

    metadata: dict[str, Any] = {}
    if detected.startswith("image/"):
        metadata = _validate_image(data, settings)
    elif detected == "application/pdf":
        metadata = _validate_pdf(data, settings)
    elif detected == "text/csv":
        metadata = _validate_csv(data)

    return ValidatedUpload(
        filename=Path(filename).name[:200] or f"upload.{ALLOWED_MEDIA_TYPES[detected]}",
        media_type=detected,
        extension=ALLOWED_MEDIA_TYPES[detected],
        size_bytes=len(data),
        metadata=metadata,
    )


def _validate_image(data: bytes, settings: Settings) -> dict[str, Any]:
    prev_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ValidationError("Invalid image dimensions")
            if width * height > settings.max_image_pixels:
                raise PayloadTooLargeError(
                    f"Image pixel count ({width * height}) exceeds limit ({settings.max_image_pixels})"
                )
            img.verify()
        return {"width": width, "height": height}
    except (PayloadTooLargeError, ValidationError):
        raise
    except Image.DecompressionBombError as exc:
        raise PayloadTooLargeError("Image exceeds decompression pixel limit") from exc
    except Exception as exc:
        raise ValidationError(f"Malformed image file: {exc}") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_limit


def _validate_pdf(data: bytes, settings: Settings) -> dict[str, Any]:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValidationError(f"Malformed PDF document: {exc}") from exc

    try:
        page_count = doc.page_count
        if page_count < 1:
            raise ValidationError("PDF contains zero pages")
        if page_count > settings.max_pdf_pages:
            raise PayloadTooLargeError(
                f"PDF page count ({page_count}) exceeds limit ({settings.max_pdf_pages})"
            )
        return {"page_count": page_count}
    finally:
        doc.close()


def _validate_csv(data: bytes) -> dict[str, Any]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be valid UTF-8 text") from exc

    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if len(rows) < 2:
        raise ValidationError("CSV must contain a header row and at least one data row")
    header = [h.strip() for h in rows[0]]
    if not header or any(not col for col in header):
        raise ValidationError("CSV header contains empty column names")
    if len(set(header)) != len(header):
        raise ValidationError("CSV header contains duplicate column names")
    expected_cols = len(header)
    for idx, row in enumerate(rows[1:], start=2):
        if len(row) != expected_cols:
            raise ValidationError(
                f"CSV row {idx} has {len(row)} columns, expected {expected_cols}"
            )
    return {"columns": header, "row_count": len(rows) - 1}
