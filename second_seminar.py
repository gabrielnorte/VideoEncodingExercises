"""Video processing API for the second seminar exercises."""

import json
import shutil
import subprocess
import tempfile
import uuid
from collections import Counter
from pathlib import Path

import ffmpeg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse


app = FastAPI()
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs" / "sem2"
CHROMA_FORMATS = {"yuv420p", "yuv422p", "yuv444p"}


def _save_upload(file: UploadFile) -> Path:
    suffix = Path(file.filename or "").suffix
    if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
        suffix = ".video"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
        shutil.copyfileobj(file.file, temp)
    return Path(temp.name)


def _ffprobe_summary(path: Path) -> dict:
    """Return compact ffprobe JSON fields for every stream."""
    probe = ffmpeg.probe(str(path))
    fields = (
        "index", "codec_type", "codec_name", "profile", "level",
        "width", "height", "pix_fmt", "avg_frame_rate", "r_frame_rate",
        "channels", "channel_layout", "sample_rate", "bit_rate", "duration",
        "has_b_frames", "nb_frames",
    )
    return {
        "streams": [
            {key: stream[key] for key in fields if key in stream}
            for stream in probe.get("streams", [])
        ],
        "format": {
            key: probe.get("format", {})[key]
            for key in ("format_name", "duration", "bit_rate")
            if key in probe.get("format", {})
        },
    }


def _video_stream(probe: dict) -> dict:
    stream = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    if stream is None:
        raise HTTPException(status_code=400, detail="Uploaded file has no video stream.")
    return stream


def _file_response(path: Path, filename: str) -> FileResponse:
    summary = _ffprobe_summary(path)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=filename,
        headers={"X-FFprobe-JSON": json.dumps(summary, separators=(",", ":"))},
    )


@app.post("/resolution")
@app.post("/chroma-subsample")
def change_resolution_and_chroma(
    file: UploadFile = File(...),
    width: int | None = Form(None),
    height: int | None = Form(None),
    pixel_format: str = Form("yuv420p"),
):
    """Resize video and select yuv420p, yuv422p, or yuv444p.

    Omit both dimensions to keep the input resolution and change only chroma format.
    """
    if pixel_format not in CHROMA_FORMATS:
        raise HTTPException(400, "pixel_format must be yuv420p, yuv422p, or yuv444p.")
    if (width is None) != (height is None):
        raise HTTPException(400, "Provide both width and height, or omit both.")
    if width is not None and (width <= 0 or height <= 0):
        raise HTTPException(400, "Width and height must be positive.")
    if pixel_format == "yuv420p" and width is not None and (width % 2 or height % 2):
        raise HTTPException(400, "yuv420p requires even width and height.")
    if pixel_format == "yuv422p" and width is not None and width % 2:
        raise HTTPException(400, "yuv422p requires an even width.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        source_video = _video_stream(probe)
        out_width = width if width is not None else int(source_video["width"])
        out_height = height if height is not None else int(source_video["height"])

        output_path = OUTPUT_DIR / (
            f"video_{out_width}x{out_height}_{pixel_format}_{uuid.uuid4().hex}.mp4"
        )
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        command = ["ffmpeg", "-hide_banner", "-y", "-i", str(input_path), "-map", "0:v:0"]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-map", "0:a?"]
        if width is not None:
            command += ["-vf", f"scale={out_width}:{out_height}"]
        command += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", pixel_format,
        ]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-c:a", "aac", "-b:a", "128k"]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(
            output_path,
            f"resized_{out_width}x{out_height}_{pixel_format}.mp4",
        )
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/package-bbb")
def package_bbb(file: UploadFile = File(...)):
    """Return a 20-second MP4 with video plus AAC mono, MP3 stereo, and AC-3 tracks."""
    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)
        if not any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            raise HTTPException(status_code=400, detail="Uploaded file has no audio stream.")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"bbb_20s_{uuid.uuid4().hex}.mp4"
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(input_path),
            "-t", "20",
            "-map", "0:v:0",
            "-map", "0:a:0", "-map", "0:a:0", "-map", "0:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a:0", "aac", "-ac:a:0", "1", "-b:a:0", "128k",
            "-metadata:s:a:0", "title=AAC mono",
            "-c:a:1", "libmp3lame", "-ac:a:1", "2", "-b:a:1", "96k",
            "-metadata:s:a:1", "title=MP3 stereo 96k",
            "-c:a:2", "ac3", "-ac:a:2", "2", "-b:a:2", "192k",
            "-metadata:s:a:2", "title=AC3 stereo",
            "-disposition:a:0", "default",
            "-disposition:a:1", "0",
            "-disposition:a:2", "0",
            "-movflags", "+faststart", str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

        summary = _ffprobe_summary(output_path)
        streams = summary["streams"]
        if sum(s.get("codec_type") == "video" for s in streams) != 1:
            raise RuntimeError("Output validation failed: expected one video track.")
        if sum(s.get("codec_type") == "audio" for s in streams) != 3:
            raise RuntimeError("Output validation failed: expected three audio tracks.")
        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename="bbb_20s_4tracks.mp4",
            headers={"X-FFprobe-JSON": json.dumps(summary, separators=(",", ":"))},
        )
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    except Exception:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/track-counter")
def track_counter(file: UploadFile = File(...)):
    """Count MP4 streams and return each track's type and codec via FFprobe."""
    if Path(file.filename or "").suffix.lower() != ".mp4":
        raise HTTPException(status_code=415, detail="Upload an .mp4 file.")

    input_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        format_names = set(probe.get("format", {}).get("format_name", "").split(","))
        if "mp4" not in format_names:
            raise HTTPException(status_code=415, detail="The uploaded file is not an MP4 container.")

        streams = probe.get("streams", [])
        counts = Counter(stream.get("codec_type", "unknown") for stream in streams)
        fields = (
            "index", "codec_type", "codec_name", "profile", "codec_tag_string",
            "width", "height", "pix_fmt", "channels", "channel_layout", "sample_rate",
        )
        tracks = [
            {key: stream[key] for key in fields if key in stream}
            for stream in streams
        ]
        return {
            "filename": file.filename,
            "container": "mp4",
            "total_tracks": len(streams),
            "track_counts": dict(counts),
            "tracks": tracks,
        }
    except HTTPException:
        raise
    except ffmpeg.Error as exc:
        raise HTTPException(status_code=422, detail="FFprobe could not read this MP4.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/macroblocks-motion-vectors")
def macroblocks_motion_vectors(
    file: UploadFile = File(...),
    duration_seconds: int | None = Form(None),
    macroblock_size: int = Form(16),
):
    """Overlay a macroblock grid and decoded motion vectors on the video."""
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")
    if macroblock_size < 8 or macroblock_size > 64 or macroblock_size % 8:
        raise HTTPException(400, "macroblock_size must be a multiple of 8 from 8 to 64.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"macroblocks_motion_{uuid.uuid4().hex}.mp4"
        filter_chain = (
            "codecview=mv=pf+bf+bb,"
            f"drawgrid=width={macroblock_size}:height={macroblock_size}:"
            "thickness=1:color=lime@0.35"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-flags2", "+export_mvs",
            "-i", str(input_path), "-map", "0:v:0",
            "-vf", filter_chain, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
        ]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(output_path, "macroblocks_motion_vectors.mp4")
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/yuv-histogram")
def yuv_histogram(
    file: UploadFile = File(...),
    duration_seconds: int | None = Form(None),
    display_mode: str = Form("stack"),
):
    """Return a video of the per-frame Y, U, and V histograms."""
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")
    if display_mode not in {"stack", "parade", "overlay"}:
        raise HTTPException(400, "display_mode must be stack, parade, or overlay.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"yuv_histogram_{uuid.uuid4().hex}.mp4"
        filter_chain = (
            "format=yuv444p,"
            f"histogram=display_mode={display_mode}:components=7:"
            "level_height=128:scale_height=8:colors_mode=coloronblack"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(input_path),
            "-map", "0:v:0", "-vf", filter_chain, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
        ]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(output_path, "yuv_histogram.mp4")
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/encode-bbb")
def encode_bbb(
    file: UploadFile = File(...),
    g: int = Form(60),
    bf: int = Form(3),
    duration_seconds: int | None = Form(None),
):
    """Encode with configurable -g/-bf and return ordered frame types/sizes."""
    """Encode with configurable -g/-bf and return ordered frame types/sizes."""
    if g < 1 or g > 1000:
        raise HTTPException(400, "g must be between 1 and 1000 frames.")
    if bf < 0 or bf > 16:
        raise HTTPException(400, "bf must be between 0 and 16.")
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")

    input_path = None
    output_path = None
    sequence_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"bbb_g{g}_bf{bf}_{uuid.uuid4().hex}.mp4"
        command = ["ffmpeg", "-hide_banner", "-y", "-i", str(input_path), "-map", "0:v:0"]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-map", "0:a?"]
        command += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-g", str(g), "-bf", str(bf),
            # Disable scene-cut keyframes so GOP comparisons are easier to inspect.
            "-sc_threshold", "0",
        ]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-c:a", "aac", "-b:a", "128k"]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)


        frame_result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_frames",
                "-show_entries",
                "frame=best_effort_timestamp_time,pict_type,pkt_size",
                "-of", "json", str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        raw_frames = json.loads(frame_result.stdout).get("frames", [])

        ordered = []
        for decode_index, frame in enumerate(raw_frames):
            timestamp_text = frame.get("best_effort_timestamp_time")
            timestamp = float(timestamp_text) if timestamp_text is not None else None
            ordered.append((timestamp, decode_index, frame))
        ordered.sort(key=lambda item: (
            item[0] is None,
            item[0] if item[0] is not None else item[1],
            item[1],
        ))

        frames = [
            {
                "frame_number": display_index,
                "timestamp_seconds": timestamp,
                "type": frame.get("pict_type"),
                "size_bytes": int(frame["pkt_size"]) if frame.get("pkt_size") else None,
            }
            for display_index, (timestamp, _decode_index, frame) in enumerate(ordered)
        ]
        return {
            "encoded_video": str(output_path.relative_to(Path(__file__).resolve().parent)),
            "g": g,
            "bf": bf,
            "frame_order": "presentation_timestamp",
            "frame_count": len(frames),
            "frame_type_counts": dict(Counter(frame["type"] for frame in frames)),
            "total_frame_packet_size_bytes": sum(
                frame["size_bytes"] or 0 for frame in frames
            ),
            "frames": frames,
        }
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        if sequence_path:
            sequence_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        if sequence_path:
            sequence_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()