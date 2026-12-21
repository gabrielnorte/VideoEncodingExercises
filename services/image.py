"""Image operations done with FFmpeg (resize, chroma subsampling).

Everything works on bytes: the image goes into ffmpeg through stdin and the
result comes back through stdout as PNG, so no temporary files are needed.
"""
import io

import ffmpeg
from PIL import Image, UnidentifiedImageError

from . import ffmpeg_client
from .errors import FFmpegUnavailable, ImageProcessingError  # noqa: F401  (re-exported)

# Chroma subsampling mode -> FFmpeg planar pixel format
SUBSAMPLING_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}


def probe_size(data, max_pixels):
    """Validate and fully decode an uploaded image."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            img.verify()

        with Image.open(io.BytesIO(data)) as img:
            img.load()

    except (UnidentifiedImageError, OSError, ValueError, IndexError) as exc:
        raise ImageProcessingError(
            "the uploaded file is not a valid image"
        ) from exc

    if width * height > max_pixels:
        raise ImageProcessingError(
            f"image too large: {width}x{height} (max {max_pixels} pixels)"
        )

    return width, height


def _run_ffmpeg(data, filters):
    """Pipe `data` through the given [(name, args...)] filters and return PNG bytes."""
    stream = ffmpeg.input("pipe:0")
    for name, *args in filters:
        stream = stream.filter(name, *args)
    stream = stream.output("pipe:1", format="image2pipe", vcodec="png", frames=1)
    try:
        out, _ = stream.run(input=data, capture_stdout=True, capture_stderr=True)
    except ffmpeg.Error as exc:
        detail = (exc.stderr or b"").decode(errors="replace").strip().splitlines()
        raise ImageProcessingError(
            "ffmpeg failed: " + (detail[-1] if detail else "unknown error")
        ) from exc
    if not out:
        raise ImageProcessingError("ffmpeg produced no output")
    return out


def resize_image(data, width, height):
    """Scale the image to exactly width x height; returns PNG bytes.

    Runs on the FFmpeg service when FFMPEG_URL is set, otherwise locally.
    """
    if ffmpeg_client.service_url():
        return ffmpeg_client.post_image("/resize", {"width": width, "height": height}, data)
    return _run_ffmpeg(data, [("scale", width, height)])


def chroma_subsample(data, subsampling):
    """Round-trip the image through RGB -> YUV(subsampling) -> RGB; returns PNG bytes.

    4:4:4 keeps full chroma, 4:2:2 halves it horizontally and 4:2:0 halves it
    both ways. Luma is untouched, so only colour detail is lost.
    """
    try:
        pix_fmt = SUBSAMPLING_FORMATS[subsampling]
    except KeyError:
        raise ImageProcessingError(
            f"unknown subsampling {subsampling!r}; use one of {list(SUBSAMPLING_FORMATS)}"
        ) from None
    if ffmpeg_client.service_url():
        return ffmpeg_client.post_image("/chroma", {"subsampling": subsampling}, data)
    return _run_ffmpeg(data, [("format", pix_fmt), ("format", "rgb24")])
