"""File upload validation: allowlist, size limits, and filename sanitization."""

from __future__ import annotations

import re
from pathlib import Path

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".md": "markdown",
    ".markdown": "markdown",
    ".html": "html",
    ".htm": "html",
}

ALLOWED_MIME_PREFIXES = (
    "application/pdf",
    "text/markdown",
    "text/plain",
    "text/html",
    "application/xhtml+xml",
    "application/octet-stream",  # Some browsers send this for .md
)


class FileValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from uploaded filenames."""
    base = Path(filename).name
    if not base or base in {".", ".."}:
        raise FileValidationError("Invalid filename.")
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    if not cleaned:
        raise FileValidationError("Filename contains no valid characters.")
    return cleaned[:160]


def validate_upload(
    filename: str,
    content: bytes,
    content_type: str | None,
    max_upload_mb: int = 20,
) -> tuple[str, str]:
    """Validate extension, MIME type, non-empty content, and size limit.

    Returns (sanitized_filename, normalized_file_type).
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS.keys()))
        raise FileValidationError(f"Unsupported file type '{ext}'. Allowed types: {allowed}.")

    file_type = ALLOWED_EXTENSIONS[ext]
    max_bytes = max_upload_mb * 1024 * 1024
    if len(content) == 0:
        raise FileValidationError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise FileValidationError(
            f"File exceeds maximum allowed size of {max_upload_mb} MB."
        )

    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        if ct and ct not in ALLOWED_MIME_PREFIXES:
            raise FileValidationError(f"Unsupported content type '{ct}'.")

    # Magic-byte sanity check for PDF uploads
    if file_type == "pdf" and not content.startswith(b"%PDF"):
        raise FileValidationError("File has .pdf extension but invalid PDF header.")

    return safe_name, file_type
