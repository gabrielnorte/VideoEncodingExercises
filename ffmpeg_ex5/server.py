#!/usr/bin/env python3
"""HTTP server that runs inside the FFmpeg container.

It exposes a few fixed FFmpeg operations over HTTP (no arbitrary command
execution). The image travels in the request body and the PNG result comes
back in the response body. Standard library only.

    GET  /health                           -> {"status": "ok"}
    GET  /version                          -> output of `ffmpeg -version` (text)
    POST /resize?width=W&height=H          -> PNG   (body = image bytes)
    POST /chroma?subsampling=4:4:4|4:2:2|4:2:0  -> PNG   (body = image bytes)
"""
import json
import math
import re
import tempfile
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

MAX_BODY = 20 * 1024 * 1024  # 20 MB
MAX_PIXELS_JPEG = 1_000_000
MAX_SIDE = 8192
FFMPEG_TIMEOUT = 60  # seconds

SUBSAMPLING = {"4:4:4": "yuv444p", "4:2:2": "yuv422p", "4:2:0": "yuv420p"}


class FFmpegFailed(Exception):
    pass


def run_ffmpeg(data, video_filter):
    """Pipe `data` through ffmpeg with the given -vf chain; return PNG bytes."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", "pipe:0",
        "-vf", video_filter,
        "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, timeout=FFMPEG_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise FFmpegFailed("ffmpeg timed out") from None
    if proc.returncode != 0 or not proc.stdout:
        lines = proc.stderr.decode(errors="replace").strip().splitlines()
        raise FFmpegFailed(lines[-1] if lines else "unknown error")
    return proc.stdout


def ffmpeg_version_text():
    proc = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=10)
    return proc.stdout


def _int_param(query, name):
    try:
        value = int(query[name][0])
    except (KeyError, ValueError):
        raise ValueError(f"query parameter '{name}' must be an integer") from None
    if not 1 <= value <= MAX_SIDE:
        raise ValueError(f"'{name}' must be between 1 and {MAX_SIDE}")
    return value

def validate_image(data):
    """Validate image and enforce maximum pixel count."""
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-f", "image2pipe",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=s=x:p=0",
                "pipe:0",
            ],
            input=data,
            capture_output=True,
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("image validation timed out") from None

    if proc.returncode != 0 or not proc.stdout:
        raise ValueError("uploaded file is not a supported image")

    try:
        width, height = map(
            int, proc.stdout.decode().strip().split("x")[:2]
        )
    except (ValueError, IndexError):
        raise ValueError("could not determine image dimensions") from None

    if width <= 0 or height <= 0:
        raise ValueError("invalid image dimensions")

    if width * height > MAX_PIXELS_JPEG:
        raise ValueError(
            f"image too large: {width}x{height} "
            f"(maximum {MAX_PIXELS_JPEG} pixels)"
        )

    return width, height


def _run_bytes(command, timeout=FFMPEG_TIMEOUT):
    proc = subprocess.run(command, capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip().splitlines()
        raise FFmpegFailed(detail[-1] if detail else "ffmpeg command failed")
    return proc.stdout


def _encode_candidate(source_path, codec, parameter, output_path):
    if codec == "jpeg":
        command = ["ffmpeg", "-v", "error", "-y", "-i", source_path,
                   "-frames:v", "1", "-c:v", "mjpeg", "-q:v", str(parameter),
                   "-f", "image2", output_path]
    else:
        command = ["ffmpeg", "-v", "error", "-y", "-i", source_path,
                   "-frames:v", "1", "-c:v", "jpeg2000", "-pred", "dwt97int",
                   "-layer_rates", str(parameter), "-f", "image2", output_path]
    _run_bytes(command)


def _best_size_encode(source_path, codec, target_bytes, output_path):
    """Try codec quality/rate settings and keep the result nearest target bytes."""
    if codec == "jpeg":
        candidates = range(2, 32)  # FFmpeg MJPEG qscale: lower means better quality/larger
    else:
        # JPEG 2000 layer rates: larger values request more compression.
        candidates = [1, 2, 3, 4, 5, 7, 10, 14, 20, 28, 40, 56, 80, 112,
                      160, 224, 320, 448, 640, 896, 1280, 1792, 2500, 3500]
    best = None
    with tempfile.TemporaryDirectory(prefix="codec-candidate-") as directory:
        candidate_path = os.path.join(directory, "candidate." + ("jpg" if codec == "jpeg" else "jp2"))
        for parameter in candidates:
            try:
                _encode_candidate(source_path, codec, parameter, candidate_path)
                size = os.path.getsize(candidate_path)
            except (FFmpegFailed, OSError):
                continue
            distance = abs(size - target_bytes)
            # Tie-break toward larger output (usually better quality).
            score = (distance, -size)
            if best is None or score < best[0]:
                best = (score, parameter, size)
        if best is None:
            raise FFmpegFailed(f"FFmpeg could not encode {codec}")
        _encode_candidate(source_path, codec, best[1], output_path)
    return {"size_bytes": best[2], "parameter": best[1],
            "target_size_bytes": target_bytes,
            "size_delta_bytes": best[2] - target_bytes}


def _metric_value(source_path, encoded_path, metric):
    if metric == "psnr":
        filt = "psnr"
    else:
        filt = "ssim"
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", source_path, "-i", encoded_path,
         "-lavfi", f"[0:v][1:v]{filt}", "-f", "null", "-"],
        capture_output=True, text=True, timeout=FFMPEG_TIMEOUT
    )
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines()
        raise FFmpegFailed(lines[-1] if lines else f"{metric} filter failed")
    if metric == "psnr":
        matches = re.findall(r"average:([0-9.]+|inf)", proc.stderr)
        if not matches:
            raise FFmpegFailed("Could not parse FFmpeg PSNR output")
        return None if matches[-1] == "inf" else float(matches[-1])
    matches = re.findall(r"All:([0-9.]+)", proc.stderr)
    if not matches:
        raise FFmpegFailed("Could not parse FFmpeg SSIM output")
    return float(matches[-1])


def run_codec_battle(data, target_bytes):
    if not data:
        raise ValueError("empty image")
    if not 128 <= target_bytes <= 10 * 1024 * 1024:
        raise ValueError("target_size_bytes must be between 128 and 10485760")
    with tempfile.TemporaryDirectory(prefix="codec-battle-") as directory:
        source = os.path.join(directory, "source.bin")
        jpeg = os.path.join(directory, "result.jpg")
        jp2 = os.path.join(directory, "result.jp2")
        with open(source, "wb") as stream:
            stream.write(data)
        # Validate input and obtain dimensions.
        width, height = validate_image(data)
        jpeg_info = _best_size_encode(source, "jpeg", target_bytes, jpeg)
        jp2_info = _best_size_encode(source, "jp2", target_bytes, jp2)
        results = {}
        for name, encoded, info in (("jpeg", jpeg, jpeg_info), ("jpeg2000", jp2, jp2_info)):
            results[name] = {
                **info,
                "psnr_db": _metric_value(source, encoded, "psnr"),
                "ssim": _metric_value(source, encoded, "ssim"),
            }
        return {
            "width": width, "height": height,
            "target_size_bytes": target_bytes,
            "codecs": results,
            "artifact_notes": {
                "jpeg": "8x8 block boundaries may become visible as blocking, especially at low bitrates.",
                "jpeg2000": "Wavelet coding avoids 8x8 blocking; stronger compression may produce ringing near edges or a smoother/blurred appearance."
            },
            "metric_source": "FFmpeg psnr and ssim filters"
        }


class Handler(BaseHTTPRequestHandler):
    server_version = "ffmpeg-service/1.0"

    # ---- helpers ----
    def _send(self, status, body=b"", content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, detail):
        self._send(status, json.dumps({"detail": detail}).encode())

    def _read_body(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdigit():
            self._error(411, "Content-Length header required")
            return None
        length = int(length)
        if length == 0:
            self._error(400, "empty body")
            return None
        if length > MAX_BODY:
            self._error(413, f"body larger than {MAX_BODY} bytes")
            return None
        return self.rfile.read(length)

    # ---- routes ----
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, json.dumps({"status": "ok"}).encode())
        elif path == "/version":
            self._send(200, ffmpeg_version_text().encode(), "text/plain; charset=utf-8")
        else:
            self._error(404, "not found")

    def do_POST(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)

        if url.path == "/resize":
            try:
                width, height = _int_param(query, "width"), _int_param(query, "height")
            except ValueError as exc:
                return self._error(400, str(exc))
            video_filter = f"scale={width}:{height}"
        elif url.path == "/chroma":
            mode = query.get("subsampling", [""])[0]
            if mode not in SUBSAMPLING:
                return self._error(400, f"subsampling must be one of {list(SUBSAMPLING)}")
            video_filter = f"format={SUBSAMPLING[mode]},format=rgb24"
        elif url.path == "/battle":
            try:
                target_bytes = int(query.get("target_size_bytes", [""])[0])
            except (ValueError, IndexError):
                return self._error(400, "target_size_bytes must be an integer")
            data = self._read_body()
            if data is None:
                return
            try:
                result = run_codec_battle(data, target_bytes)
            except ValueError as exc:
                return self._error(400, str(exc))
            except (FFmpegFailed, subprocess.SubprocessError, OSError) as exc:
                return self._error(422, f"codec battle failed: {exc}")
            return self._send(200, json.dumps(result).encode(), "application/json")
        else:
            return self._error(404, "not found")

        data = self._read_body()
        if data is None:
            return

        try:
            validate_image(data)
            png = run_ffmpeg(data, video_filter)
        except ValueError as exc:
            return self._error(400, str(exc))
        except FFmpegFailed as exc:
            return self._error(422, f"ffmpeg failed: {exc}")

        self._send(200, png, "image/png")


def main():
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"ffmpeg-service listening on {host}:{port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
