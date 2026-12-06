"""Server only. Start with:  uvicorn gop_server:app --reload   (from the folder containing this file)
Do NOT run this file with python, and do not put any requests.post code in it."""
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import ffmpeg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(title="GOP explorer")
OUTPUT_DIR = Path(__file__).resolve().parent / "server_outputs"


# ---------- helpers ----------
def _save_upload(file: UploadFile) -> Path:
    suffix = Path(file.filename or "").suffix
    if not suffix or not suffix[1:].isalnum():
        suffix = ".video"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
        shutil.copyfileobj(file.file, temp)
    return Path(temp.name)


def _video_stream(probe):
    for s in probe["streams"]:
        if s.get("codec_type") == "video":
            return s
    raise HTTPException(400, "The uploaded file has no video stream.")


def _file_response(path: Path, filename: str):
    # delete the output after it has been sent
    return FileResponse(path, media_type="video/mp4", filename=filename,
                        background=BackgroundTask(path.unlink, missing_ok=True))


def _summarize(frames):
    summary = {}
    for t in ("I", "P", "B"):
        sizes = [f["size"] for f in frames if f["type"] == t]
        summary[t] = {
            "count": len(sizes),
            "total_bytes": sum(sizes),
            "avg_bytes": round(sum(sizes) / len(sizes), 1) if sizes else 0,
            "max_bytes": max(sizes) if sizes else 0,
        }
    i_pos = [f["index"] for f in frames if f["type"] == "I"]
    gop_lengths = [b - a for a, b in zip(i_pos, i_pos[1:])]
    if i_pos:
        gop_lengths.append(len(frames) - i_pos[-1])
    summary["gops"] = {"count": len(i_pos), "lengths": gop_lengths,
                       "max_length": max(gop_lengths) if gop_lengths else 0}
    summary["total_bytes"] = sum(f["size"] for f in frames)
    return summary


# ---------- endpoints ----------
@app.post("/encode-bbb")
def encode_bbb(
    file: UploadFile = File(...),
    g: int = Form(..., ge=1, le=600),
    bf: int = Form(..., ge=0, le=16),
    duration_seconds: int | None = Form(None, ge=1, le=300),
):
    """Re-encode with a fixed GOP length (g) and number of B-frames (bf)."""
    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"gop{g}_bf{bf}_{uuid.uuid4().hex}.mp4"

        cmd = ["ffmpeg", "-hide_banner", "-y", "-i", str(input_path), "-map", "0:v:0", "-an"]
        if duration_seconds is not None:
            cmd += ["-t", str(duration_seconds)]
        cmd += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-g", str(g), "-bf", str(bf),
            "-x264-params", f"keyint={g}:min-keyint={g}:scenecut=0:b-adapt=0",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return _file_response(output_path, f"gop{g}_bf{bf}.mp4")

    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        print(getattr(exc, "stderr", ""))
        raise HTTPException(422, "FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/gop-explorer")
def gop_explorer(
    file: UploadFile = File(...),
    max_frames: int | None = Form(None, ge=1, le=100000),
    include_frames: bool = Form(True),
):
    """Return the I/P/B sequence and the size of every frame."""
    input_path = None
    try:
        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))

        cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "frame=pict_type,pkt_size,pts_time,key_frame",
               "-of", "json"]
        if max_frames:
            cmd += ["-read_intervals", f"%+#{max_frames}"]
        cmd.append(str(input_path))

        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        raw = json.loads(result.stdout).get("frames", [])
        if not raw:
            raise HTTPException(422, "No video frames found.")

        frames = []
        for i, f in enumerate(raw):
            pts = f.get("pts_time")
            frames.append({
                "index": i,
                "type": f.get("pict_type", "?"),
                "size": int(f.get("pkt_size", 0)),
                "pts_time": float(pts) if pts not in (None, "N/A") else None,
                "keyframe": f.get("key_frame") == 1,
            })

        response = {"frame_count": len(frames),
                    "sequence": "".join(f["type"] for f in frames),
                    "summary": _summarize(frames)}
        if include_frames:
            response["frames"] = frames
        return response

    except HTTPException:
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(getattr(exc, "stderr", ""))
        raise HTTPException(422, "ffprobe could not analyse this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()