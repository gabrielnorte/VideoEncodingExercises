from fastapi import APIRouter, HTTPException

from services import ffmpeg_client
from services.errors import FFmpegUnavailable

router = APIRouter(prefix="/ffmpeg", tags=["ffmpeg"])


@router.get("/version")
def version():
    """`ffmpeg -version` (first line), asked to the FFmpeg container when FFMPEG_URL is set."""
    try:
        text = ffmpeg_client.version()
    except FFmpegUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "backend": ffmpeg_client.backend(),
        "service_url": ffmpeg_client.service_url() or None,
        "version": text,
    }
