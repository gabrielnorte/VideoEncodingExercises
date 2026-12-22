import json
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import ffmpeg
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

# A single-process lock: this API process runs only one ladder job at a time.
ENCODING_LADDER_LOCK = threading.Lock()
ENCODING_LADDER_TIMEOUT_SECONDS = 600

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


@dataclass(frozen=True)
class LadderRendition:
    name: str
    width: int
    height: int
    bitrate_kbps: int


ENCODING_LADDER = (
    LadderRendition("1080p", 1920, 1080, 5000),
    LadderRendition("720p", 1280, 720, 2500),
    LadderRendition("480p", 854, 480, 1000),
    LadderRendition("360p", 640, 360, 600),
)


class VideoEncoder:
    frame_rate = 30
    pixel_format = "yuv444p10le"

    def codec_options(self, bitrate_kbps: int) -> list[str]:
        raise NotImplementedError

    def encode(self, source: Path, output: Path, rendition: LadderRendition) -> None:
        width, height = rendition.width, rendition.height
        scale_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(source),
            "-map", "0:v:0", "-map", "0:a?",
            "-vf", scale_filter,
            *self.codec_options(rendition.bitrate_kbps),
            "-pix_fmt", self.pixel_format,
            "-r", str(self.frame_rate), "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", str(output),
        ]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=ENCODING_LADDER_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            # subprocess.run terminates and waits for the FFmpeg child on timeout.
            raise TimeoutError(
                f"Encoding {rendition.name} exceeded "
                f"{ENCODING_LADDER_TIMEOUT_SECONDS} seconds."
            ) from exc


class HEVC10BitEncoder(VideoEncoder):
    def codec_options(self, bitrate_kbps: int) -> list[str]:
        bitrate = f"{bitrate_kbps}k"
        return [
            "-c:v", "libx265",
            "-preset", "veryfast",
            "-threads", "2",
            "-x265-params", "pools=2:frame-threads=1",
            "-b:v", bitrate,
            "-maxrate", bitrate,
            "-bufsize", f"{bitrate_kbps * 2}k",
        ]


class EncodingLadderGenerator:
    def __init__(self, encoder: VideoEncoder):
        self.encoder = encoder

    def generate(
        self,
        source: Path,
        renditions: tuple[LadderRendition, ...],
        output_paths: list[Path],
    ) -> None:
        for rendition, output in zip(renditions, output_paths):
            self.encoder.encode(source, output, rendition)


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
        "encoders": {
            name: name in encoders
            for name in sorted(
                {"libx264", "aac", "libmp3lame", "ac3", *CODEC_ENCODERS.values()}
            )
        },
        "filters": {
            name: name in filters for name in ("codecview", "histogram", "libvmaf")
        },
        "required_for_s2": required_s2,
        "optional_for_s3": optional_s3,
    }


def _require_codec_support(codec: str) -> None:
    capabilities = _ffmpeg_capabilities()
    encoder = CODEC_ENCODERS[codec]
    if not capabilities["encoders"].get(encoder, False):
        raise HTTPException(
            503, detail=f"This FFmpeg build does not provide the {encoder} encoder."
        )


@router.post("/encoding-ladder")
def encoding_ladder(file: UploadFile = File(...)):
    """Create 30 fps HEVC renditions using 10-bit 4:4:4 video for each ladder size."""
    if not ENCODING_LADDER_LOCK.acquire(blocking=False):
        file.file.close()
        raise HTTPException(
            status_code=409,
            detail="An encoding ladder job is already running. Try again later.",
        )

    input_path = None
    output_paths = [
        OUTPUT_DIR / f"encoding_ladder_{rendition.name}_{uuid.uuid4().hex}.mp4"
        for rendition in ENCODING_LADDER
    ]
    succeeded = False
    try:
        _require_codec_support("h265")
        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        generator = EncodingLadderGenerator(HEVC10BitEncoder())
        generator.generate(input_path, ENCODING_LADDER, output_paths)

        response = {
            "codec": "hevc",
            "frame_rate_fps": VideoEncoder.frame_rate,
            "pixel_format": VideoEncoder.pixel_format,
            "bit_depth": 10,
            "chroma_subsampling": "4:4:4",
            "renditions": [
                {
                    "name": rendition.name,
                    "width": rendition.width,
                    "height": rendition.height,
                    "bitrate_kbps": rendition.bitrate_kbps,
                    "frame_rate_fps": VideoEncoder.frame_rate,
                    "filename": output.name,
                    "download_url": f"/encoding-ladder/{output.name}",
                }
                for rendition, output in zip(ENCODING_LADDER, output_paths)
            ],
        }
        succeeded = True
        return response

    except HTTPException:
        raise
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except (ffmpeg.Error, subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None)
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        raise HTTPException(
            status_code=422,
            detail=(detail or "FFmpeg could not generate the encoding ladder.")[-3000:],
        ) from exc
    finally:
        if not succeeded:
            for output in output_paths:
                output.unlink(missing_ok=True)
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()
        ENCODING_LADDER_LOCK.release()


@router.get("/encoding-ladder/{filename}")
def download_ladder_rendition(filename: str):
    """Download a rendition produced by the encoding-ladder endpoint."""
    if Path(filename).name != filename or not filename.endswith(".mp4"):
        raise HTTPException(status_code=404, detail="Encoding ladder rendition not found.")
    path = (OUTPUT_DIR / filename).resolve()
    if path.parent != OUTPUT_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Encoding ladder rendition not found.")
    return FileResponse(path, media_type="video/mp4", filename=filename)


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
    except (ffmpeg.Error, subprocess.CalledProcessError, OSError) as exc:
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
            raise HTTPException(
                503, detail="Missing FFmpeg encoders: " + ", ".join(missing_encoders)
            )
        if not capabilities["filters"].get("libvmaf", False):
            raise HTTPException(
                503,
                detail="This FFmpeg build does not provide the libvmaf filter required for codec comparison.",
            )

        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        for codec, video_args in CODEC_ARGS.items():
            container = "matroska" if codec == "vp8" else "mp4"
            extension = "mkv" if codec == "vp8" else "mp4"
            output_path = OUTPUT_DIR / f"comparison_{codec}_{uuid.uuid4().hex}.{extension}"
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

            # libvmaf expects distorted first and reference second.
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


# `uvicorn third_seminar:app` serves seminar 2 + seminar 3 endpoints together.
app = FastAPI()
app.include_router(seminar2_router)
app.include_router(router)