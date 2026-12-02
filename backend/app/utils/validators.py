"""Input validation and filename sanitization utilities."""

import re
import uuid
from pathlib import Path

from app.config import get_settings
from app.core.exceptions import ValidationError

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """
    Sanitize a user-supplied filename to prevent path traversal and unsafe characters.
    Never trusts directory components from user input.
    """
    if not filename or not filename.strip():
        raise ValidationError("Filename cannot be empty.")

    base_name = Path(filename.replace("\\", "/")).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base_name).strip("._")
    if not cleaned:
        raise ValidationError("Filename contains no valid characters.")
    return cleaned[:150]


def validate_upload_file(filename: str, file_size: int) -> tuple[str, str]:
    """
    Validate uploaded dataset filename, extension, and size.
    Returns (sanitized_filename, file_format).
    """
    settings = get_settings()
    sanitized = sanitize_filename(filename)
    ext = Path(sanitized).suffix.lower()

    if ext not in settings.allowed_extensions_set:
        allowed = ", ".join(sorted(settings.allowed_extensions_set))
        raise ValidationError(f"Unsupported file type '{ext}'. Allowed types: {allowed}.")

    if file_size <= 0:
        raise ValidationError("Uploaded file is empty.")

    if file_size > settings.max_upload_size_bytes:
        raise ValidationError(
            f"File size ({file_size} bytes) exceeds maximum allowed limit of "
            f"{settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    return sanitized, ext.lstrip(".")


def validate_uuid(value: str, field_name: str = "id") -> str:
    """Validate that a string is a canonical UUID."""
    try:
        parsed = uuid.UUID(str(value))
        return str(parsed)
    except ValueError as exc:
        raise ValidationError(f"Invalid UUID format for '{field_name}'.") from exc
