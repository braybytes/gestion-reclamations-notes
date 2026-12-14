"""Attachment validation: PDF/JPG/PNG checked by extension AND file signature."""

from pathlib import Path

from django.core.exceptions import ValidationError

from core.i18n import t

MAX_FILES = 5
MAX_SIZE = 5 * 1024 * 1024

# extension -> (content type, accepted signatures)
ALLOWED = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
}


def _head(upload, size=16) -> bytes:
    upload.seek(0)
    head = upload.read(size)
    upload.seek(0)
    return head


def clean_original_name(name: str) -> str:
    """Keep a display name only (no path); the stored name is random anyway."""
    base = Path(str(name).replace("\\", "/")).name
    return "".join(ch for ch in base if ch.isprintable())[:255] or "file"


def validate_attachments(files) -> list[tuple[object, str, str]]:
    """Return ``[(upload, extension, content_type)]`` or raise ValidationError (all messages)."""
    files = [f for f in files if f]
    if len(files) > MAX_FILES:
        raise ValidationError(
            t("claims.errors.too_many_files", max=MAX_FILES), code="too_many_files"
        )
    errors, valid = [], []
    for upload in files:
        name = clean_original_name(upload.name)
        extension = Path(name).suffix.lower()
        if extension not in ALLOWED:
            errors.append(
                ValidationError(t("claims.errors.file_type", name=name), code="file_type")
            )
            continue
        if upload.size > MAX_SIZE:
            errors.append(
                ValidationError(
                    t("claims.errors.file_size", name=name, max_mb=MAX_SIZE // (1024 * 1024)),
                    code="file_size",
                )
            )
            continue
        content_type, signatures = ALLOWED[extension]
        if not any(_head(upload).startswith(sig) for sig in signatures):
            errors.append(
                ValidationError(t("claims.errors.file_signature", name=name), code="file_signature")
            )
            continue
        valid.append((upload, extension, content_type))
    if errors:
        raise ValidationError(errors)
    return valid
