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
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

MAX_BODY = 20 * 1024 * 1024  # 20 MB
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
        else:
            return self._error(404, "not found")

        data = self._read_body()
        if data is None:
            return
        try:
            png = run_ffmpeg(data, video_filter)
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
