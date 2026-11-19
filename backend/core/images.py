"""Validation for images uploaded by reporters (chat attachments and vision follow-ups)."""
import base64
import binascii
from typing import Optional

from fastapi import HTTPException

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 15 * 1024 * 1024


def _sniff(data: bytes) -> Optional[str]:
    """Identify the real format from magic bytes so a renamed file can't slip through."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image(image_b64: Optional[str], image_type: Optional[str]) -> None:
    """Raise 400/415/413 unless the payload is a real, reasonably sized JPEG/PNG/WebP/GIF."""
    if not image_b64:
        return
    declared = (image_type or "image/jpeg").lower()
    if declared not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported image type. Use JPEG, PNG, WebP or GIF.")
    try:
        data = base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="Image data is not valid base64.")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large (15 MB max).")
    if _sniff(data) is None:
        raise HTTPException(status_code=415, detail="File content is not a supported image.")
