"""Talks to the FFmpeg container over HTTP.

If the environment variable FFMPEG_URL is set (e.g. http://ffmpeg:8080 in
docker-compose) the API sends work to that service. If it is not set, the
services fall back to the local ffmpeg binary (plain `docker run` / tests).
"""
import os
import subprocess

import httpx

from .errors import FFmpegUnavailable, ImageProcessingError

REQUEST_TIMEOUT = 60  # seconds


def service_url():
    return os.getenv("FFMPEG_URL", "").strip().rstrip("/")


def backend():
    return "remote" if service_url() else "local"


def _detail(response):
    try:
        return response.json().get("detail", response.text)
    except ValueError:
        return response.text


def post_image(path, params, data):
    """POST raw image bytes to the FFmpeg service and return the PNG bytes."""
    url = service_url()
    try:
        response = httpx.post(
            url + path,
            params=params,
            content=data,
            headers={"Content-Type": "application/octet-stream"},
            timeout=REQUEST_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise FFmpegUnavailable(
            f"ffmpeg service unreachable at {url} ({exc.__class__.__name__})"
        ) from exc

    if response.status_code == 200:
        return response.content
    if response.status_code in (400, 411, 413, 415, 422):
        raise ImageProcessingError(_detail(response))
    raise FFmpegUnavailable(f"ffmpeg service returned HTTP {response.status_code}")


def version():
    """First line of `ffmpeg -version`, from the service or the local binary."""
    url = service_url()
    if url:
        try:
            response = httpx.get(url + "/version", timeout=10)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FFmpegUnavailable(
                f"ffmpeg service unreachable at {url} ({exc.__class__.__name__})"
            ) from exc
        text = response.text
    else:
        try:
            text = subprocess.run(
                ["ffmpeg", "-version"], capture_output=True, text=True, timeout=10, check=True
            ).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            raise FFmpegUnavailable("local ffmpeg binary not available") from exc
    return text.splitlines()[0] if text else ""


def battle(data, target_size_bytes):
    """Run JPEG vs JPEG 2000 in the dedicated FFmpeg HTTP container."""
    url = service_url()
    if not url:
        raise FFmpegUnavailable("codec battle requires the FFmpeg service; start with docker compose")
    try:
        response = httpx.post(
            url + "/battle",
            params={"target_size_bytes": target_size_bytes},
            content=data,
            headers={"Content-Type": "application/octet-stream"},
            timeout=180,
        )
    except httpx.HTTPError as exc:
        raise FFmpegUnavailable(f"ffmpeg service unreachable at {url} ({exc.__class__.__name__})") from exc
    if response.status_code == 200:
        return response.json()
    try:
        detail = response.json().get("detail", response.text)
    except ValueError:
        detail = response.text
    if response.status_code in (400, 413, 415, 422):
        raise ImageProcessingError(detail)
    raise FFmpegUnavailable(f"ffmpeg service returned HTTP {response.status_code}: {detail}")
