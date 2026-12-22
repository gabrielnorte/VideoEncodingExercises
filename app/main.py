from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.history import capture_output, clean_history_storage, router as history_router
from app.routers import color, dwt_battle, ffmpeg, health, image, jpeg

# Seminar 2 / 3 video endpoints (defined in second_seminar.py and third_seminar.py)
from second_seminar import router as seminar2_router
from third_seminar import router as seminar3_router

app = FastAPI(title="Practice 1")
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
clean_history_storage()


@app.middleware("http")
async def record_processed_media(request: Request, call_next):
    response = await call_next(request)
    content_type = response.headers.get("content-type", "").lower()
    if (
        request.method == "POST"
        and 200 <= response.status_code < 300
        and content_type.startswith(("video/", "image/"))
    ):
        media_type = content_type.split(";", 1)[0]
        headers = dict(response.headers)
        return StreamingResponse(
            capture_output(request.url.path, media_type, response.body_iterator),
            status_code=response.status_code,
            headers=headers,
            background=response.background,
        )
    return response


@app.get("/", include_in_schema=False)
def frontend():
    return FileResponse(STATIC_DIR / "index.html")


app.include_router(health.router)
app.include_router(color.router)
app.include_router(ffmpeg.router)
app.include_router(image.router)
app.include_router(jpeg.router)
app.include_router(dwt_battle.router)
app.include_router(seminar2_router, tags=["seminar 2 - video"])
app.include_router(seminar3_router, tags=["seminar 3 - codecs"])
app.include_router(history_router)
