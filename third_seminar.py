import subprocess
import uuid
from pathlib import Path
from typing import Literal

import ffmpeg
import json
import time
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from second_seminar import (
    OUTPUT_ROOT,
    _file_response,
    _save_upload,
    _video_stream,
    router as seminar2_router,
)


router = APIRouter()
OUTPUT_DIR = OUTPUT_ROOT / "sem3"

CODEC_ARGS = {
    "vp8": ["-c:v", "libvpx", "-crf", "30", "-b:v", "0"],
    "vp9": ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0"],
    "h265": ["-c:v", "libx265", "-preset", "medium", "-crf", "28", "-tag:v", "hvc1"],
    "av1": ["-c:v", "libsvtav1", "-preset", "8", "-crf", "35"],
}

CODEC_ENCODERS = {
    "vp8": "libvpx",
    "vp9": "libvpx-vp9",
    "h265": "libx265",
    "av1": "libsvtav1",
}


def _ffmpeg_capabilities() -> dict:
    """Inspect the FFmpeg binary actually used by this API container."""
    try:
        encoder_result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            check=True, capture_output=True, text=True,
        )
        filter_result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            check=True, capture_output=True, text=True,
        )
        version_result = subprocess.run(
            ["ffmpeg", "-version"], check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HTTPException(503, detail="FFmpeg is unavailable in the API container.") from exc

    encoders = {
        line.split()[1]
        for line in encoder_result.stdout.splitlines()
        if len(line.split()) >= 2 and line.split()[0][:1] in {"V", "A", "S"}
    }
    filters = {
        parts[1]
        for line in filter_result.stdout.splitlines()
        if len(parts := line.split()) >= 3 and "->" in parts[2]
    }
    required_s2 = {
        "libx264": "libx264" in encoders,
        "aac": "aac" in encoders,
        "libmp3lame": "libmp3lame" in encoders,
        "ac3": "ac3" in encoders,
        "codecview": "codecview" in filters,
        "histogram": "histogram" in filters,
    }
    optional_s3 = {
        **{name: encoder in encoders for name, encoder in CODEC_ENCODERS.items()},
        "libvmaf": "libvmaf" in filters,
    }
    return {
        "version": version_result.stdout.splitlines()[0] if version_result.stdout else "unknown",
        "encoders": {name: name in encoders for name in sorted(
            {"libx264", "aac", "libmp3lame", "ac3", *CODEC_ENCODERS.values()}
        )},
        "filters": {name: name in filters for name in ("codecview", "histogram", "libvmaf")},
        "required_for_s2": required_s2,
        "optional_for_s3": optional_s3,
    }


def _require_codec_support(codec: str) -> None:
    capabilities = _ffmpeg_capabilities()
    encoder = CODEC_ENCODERS[codec]
    if not capabilities["encoders"].get(encoder, False):
        raise HTTPException(503, detail=f"This FFmpeg build does not provide the {encoder} encoder.")


@router.get("/video-capabilities")
def video_capabilities():
    """Report encoder and filter support in the running API container."""
    return _ffmpeg_capabilities()


@router.post("/convert-codec")
def convert_codec(
    file: UploadFile = File(...),
    codec: Literal["vp8", "vp9", "h265", "av1"] = Form(...),
):
    input_path = None
    output_path = None

    try:
        _require_codec_support(codec)
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        container = "matroska" if codec == "vp8" else "mp4"
        extension = "mkv" if codec == "vp8" else "mp4"
        output_path = OUTPUT_DIR / f"converted_{codec}_{uuid.uuid4().hex}.{extension}"

        command = [
            "ffmpeg", "-hide_banner", "-y",
            "-i", str(input_path),
            "-map", "0:v:0",
            "-map", "0:a?",
            *CODEC_ARGS[codec],
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
        ]

        if container == "matroska":
            command += ["-f", "matroska"]
        else:
            command += ["-movflags", "+faststart"]

        command.append(str(output_path))

        subprocess.run(command, check=True, capture_output=True, text=True)

        if codec == "vp8":
            return FileResponse(
                output_path,
                media_type="video/x-matroska",
                filename="converted_vp8.mkv",
            )

        return _file_response(output_path, f"converted_{codec}.mp4")

    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail="FFmpeg could not process this video with the selected codec.",
        ) from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()

@router.post("/compare-codecs")
def compare_codecs(
    file: UploadFile = File(...),
    duration_seconds: int = Form(20),
):
    if duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")

    input_path = None
    results = []
    generated_paths = []

    try:
        capabilities = _ffmpeg_capabilities()
        missing_encoders = [
            CODEC_ENCODERS[codec]
            for codec in CODEC_ARGS
            if not capabilities["encoders"].get(CODEC_ENCODERS[codec], False)
        ]
        if missing_encoders:
            raise HTTPException(503, detail="Missing FFmpeg encoders: " + ", ".join(missing_encoders))
        if not capabilities["filters"].get("libvmaf", False):
            raise HTTPException(503, detail="This FFmpeg build does not provide the libvmaf filter required for codec comparison.")

        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        for codec, video_args in CODEC_ARGS.items():
            container = "matroska" if codec == "vp8" else "mp4"
            extension = "mkv" if codec == "vp8" else "mp4"
            output_path = OUTPUT_DIR / (
                f"comparison_{codec}_{uuid.uuid4().hex}.{extension}"
            )
            vmaf_log = OUTPUT_DIR / f"{output_path.stem}_vmaf.json"
            generated_paths.extend((output_path, vmaf_log))

            command = [
                "ffmpeg", "-hide_banner", "-y",
                "-i", str(input_path),
                "-t", str(duration_seconds),
                "-map", "0:v:0",
                "-map", "0:a?",
                *video_args,
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "128k",
            ]

            if container == "matroska":
                command += ["-f", "matroska"]
            else:
                command += ["-movflags", "+faststart"]

            command.append(str(output_path))

            start = time.perf_counter()
            subprocess.run(command, check=True, capture_output=True, text=True)
            encode_seconds = time.perf_counter() - start

            # FFmpeg's libvmaf filter expects distorted first, reference second.
            vmaf_command = [
                "ffmpeg", "-hide_banner", "-y",
                "-i", str(input_path),
                "-i", str(output_path),
                "-filter_complex",
                (
                    "[0:v]setpts=PTS-STARTPTS[reference];"
                    "[1:v]setpts=PTS-STARTPTS[distorted];"
                    f"[distorted][reference]libvmaf="
                    f"log_fmt=json:log_path={vmaf_log}:n_threads=4"
                ),
                "-an", "-f", "null", "-",
            ]
            subprocess.run(
                vmaf_command, check=True, capture_output=True, text=True
            )

            with vmaf_log.open() as log_file:
                vmaf_data = json.load(log_file)

            results.append({
                "codec": codec,
                "container": container,
                "output_file": output_path.name,
                "file_size_bytes": output_path.stat().st_size,
                "encoding_time_seconds": round(encode_seconds, 3),
                "vmaf_mean": vmaf_data["pooled_metrics"]["vmaf"]["mean"],
            })
            vmaf_log.unlink(missing_ok=True)

        return {
            "duration_seconds": duration_seconds,
            "outputs_directory": str(OUTPUT_DIR),
            "results": results,
        }

    except HTTPException:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        raise
    except subprocess.CalledProcessError as exc:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        detail = (exc.stderr or str(exc))[-3000:]
        raise HTTPException(422, detail=detail) from exc
    except ffmpeg.Error as exc:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        detail = exc.stderr.decode(errors="replace") if exc.stderr else str(exc)
        raise HTTPException(422, detail=detail[-3000:]) from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


# `uvicorn third_seminar:app` still serves the seminar 2 + seminar 3 endpoints together.
app = FastAPI()
app.include_router(seminar2_router)
app.include_router(router)
