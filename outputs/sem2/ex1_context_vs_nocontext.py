## NO CONTEXT:

import os
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

PROJECT = Path("/Users/pepe/PycharmProjects/VideoEncodingExercises")
SOURCE = PROJECT / "media" / "BigBuckBunny_1080p_stereo.avi"

PRESETS = {"1080p": (1920, 1080), "720p": (1280, 720), "480p": (854, 480),
           "360p": (640, 360), "180p": (320, 180)}

app = FastAPI(title="Big Buck Bunny resolution changer")


@app.get("/")
def info():
    return {"presets": PRESETS, "example": "/resize?preset=360p  or  /resize?width=640"}


@app.get("/resize")
def resize(
    preset: str | None = Query(None, description="1080p, 720p, 480p, 360p, 180p"),
    width: int | None = Query(None, ge=16, le=3840),
    height: int | None = Query(None, ge=16, le=2160),
    crf: int = Query(23, ge=0, le=51, description="H.264 quality, lower = better"),
    duration: int | None = Query(None, ge=1, le=600, description="seconds to keep (faster)"),
):
    if not SOURCE.exists():
        raise HTTPException(500, f"Source video not found: {SOURCE}")

    if preset:
        if preset not in PRESETS:
            raise HTTPException(400, f"Unknown preset. Use one of {list(PRESETS)}")
        width, height = PRESETS[preset]
    if width is None and height is None:
        raise HTTPException(400, "Give a preset, or width and/or height")

    # -2 keeps the aspect ratio and makes the value even (required by yuv420p/H.264)
    w = width if width else -2
    h = height if height else -2

    out = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    out.close()

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(SOURCE)]
    if duration:
        cmd += ["-t", str(duration)]
    cmd += [
        "-vf", f"scale={w}:{h}",
        "-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out.name,
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        os.remove(out.name)
        raise HTTPException(500, f"FFmpeg failed: {e.stderr}")

    name = f"bbb_{preset or f'{width or 'auto'}x{height or 'auto'}'}.mp4"
    return FileResponse(out.name, media_type="video/mp4", filename=name,
                        background=BackgroundTask(os.remove, out.name))

# WITH CONTEXT:

from pathlib import Path
import shutil
import tempfile
import uuid

import ffmpeg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse


app = FastAPI()
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs" / "sem2"

PIXEL_FORMATS = {"yuv420p", "yuv422p", "yuv444p"}


@app.post("/resolution")
def change_resolution(
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...),
    pixel_format: str = Form("yuv420p"),
):
    if width <= 0 or height <= 0:
        raise HTTPException(400, "Width and height must be positive.")
    if pixel_format not in PIXEL_FORMATS:
        raise HTTPException(400, "pixel_format must be yuv420p, yuv422p, or yuv444p.")
    if pixel_format == "yuv420p" and (width % 2 or height % 2):
        raise HTTPException(400, "yuv420p requires even width and height.")
    if pixel_format == "yuv422p" and width % 2:
        raise HTTPException(400, "yuv422p requires an even width.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "").suffix
    if not suffix or not suffix[1:].isalnum():
        suffix = ".video"

    input_path = None
    output_path = OUTPUT_DIR / (
        f"{uuid.uuid4().hex}_{width}x{height}_{pixel_format}.mp4"
    )

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            input_path = Path(temp.name)
            shutil.copyfileobj(file.file, temp)

        probe = ffmpeg.probe(str(input_path))
        if not any(s.get("codec_type") == "video" for s in probe["streams"]):
            raise HTTPException(400, "The uploaded file has no video stream.")

        source = ffmpeg.input(str(input_path))
        video = source.video.filter("scale", width, height)

        streams = [video]
        options = {
            "vcodec": "libx264",
            "pix_fmt": pixel_format,
            "movflags": "+faststart",
        }

        if any(s.get("codec_type") == "audio" for s in probe["streams"]):
            streams.append(source.audio)
            options["acodec"] = "aac"

        (
            ffmpeg
            .output(*streams, str(output_path), **options)
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )

    except HTTPException:
        raise
    except ffmpeg.Error as exc:
        output_path.unlink(missing_ok=True)
        raise HTTPException(422, "FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()

    return FileResponse(
        output_path,
        media_type="video/mp4",
        filename=f"resized_{width}x{height}.mp4",
    )