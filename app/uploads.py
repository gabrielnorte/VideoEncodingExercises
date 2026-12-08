"""Shared helpers for endpoints that receive an uploaded image."""
from fastapi import HTTPException, UploadFile

from services.image import ImageProcessingError, probe_size

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PIXELS = 16_000_000              # ffmpeg-based endpoints
MAX_PIXELS_JPEG = 1_000_000          # the mini-JPEG is pure Python, keep it responsive
# Reduced to 1000000 to avoid processing really large images


def read_image(file: UploadFile, max_pixels=MAX_PIXELS):
    """Return (bytes, (width, height)) of a valid uploaded image or raise an HTTP error."""
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"file larger than {MAX_UPLOAD_BYTES} bytes")
    try:
        size = probe_size(data, max_pixels)
    except ImageProcessingError as exc:
        status = 413 if "too large" in str(exc) else 415
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return data, size
