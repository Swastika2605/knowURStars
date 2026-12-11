"""Secure file validation and upload persistence utilities."""

import hashlib
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile

from backend.config import settings
from backend.utils.image_utils import get_encoded_image_dimensions

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}

# Magic-byte signatures for strict validation (beyond filename extension)
_MAGIC_SIGNATURES = {
    "jpeg": b"\xff\xd8\xff",
    "png": b"\x89PNG\r\n\x1a\n",
    "riff": b"RIFF",
}


def validate_image_bytes(data: bytes, filename: str, content_type: str | None) -> str:
    """Validate uploaded image size, extension, and magic bytes. Returns normalized extension."""
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file extension. Allowed formats: JPG, JPEG, PNG, WebP.",
        )

    if content_type and content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported MIME type '{content_type}'. Allowed: image/jpeg, image/png, image/webp.",
        )

    is_jpeg = data.startswith(_MAGIC_SIGNATURES["jpeg"])
    is_png = data.startswith(_MAGIC_SIGNATURES["png"])
    is_webp = data.startswith(_MAGIC_SIGNATURES["riff"]) and data[8:12] == b"WEBP"

    if not (is_jpeg or is_png or is_webp):
        raise HTTPException(
            status_code=400,
            detail="File content does not match a valid JPEG, PNG, or WebP image signature.",
        )

    try:
        get_encoded_image_dimensions(data)
    except ValueError as exc:
        if "maximum decoded pixel count" in str(exc):
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ext


async def save_validated_upload(file: UploadFile) -> Tuple[Path, str, bytes]:
    """Stream, size-bound, validate, and save an uploaded image safely into settings.UPLOADS_DIR."""
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    chunks = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
            )
        chunks.append(chunk)
    data = b"".join(chunks)

    ext = validate_image_bytes(data, file.filename or "upload.jpg", file.content_type)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.UPLOADS_DIR / safe_name
    dest.write_bytes(data)
    return dest, safe_name, data


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def cleanup_orphaned_uploads(referenced_paths: set[str], max_age_hours: int = 24) -> int:
    """Remove only old upload files that are not referenced by an observation."""
    import time

    cutoff = time.time() - (max_age_hours * 3600)
    removed = 0
    for folder in (settings.UPLOADS_DIR, settings.UPLOADS_DIR / "enhanced"):
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if item.is_file():
                try:
                    rel_path = "/uploads/" + item.relative_to(settings.UPLOADS_DIR).as_posix()
                    if rel_path not in referenced_paths and item.stat().st_mtime < cutoff:
                        item.unlink(missing_ok=True)
                        removed += 1
                except OSError:
                    pass
    return removed
