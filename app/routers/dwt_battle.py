"""DWT subbands plus a file-size-matched JPEG/JPEG 2000 comparison."""
import base64
import io

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image

from app.uploads import read_image
from services.dwt import DWTCodec
from services import JPEG
from services.metrics import psnr
from services.errors import FFmpegUnavailable, ImageProcessingError
from services import ffmpeg_client

router = APIRouter(prefix="/dwt", tags=["DWT / JPEG vs JPEG 2000"])


def _subband_png(array):
    arr = np.asarray(array, dtype=np.float32)
    low, high = float(np.min(arr)), float(np.max(arr))
    if high > low:
        view = np.clip((arr - low) * (255.0 / (high - low)), 0, 255).astype(np.uint8)
    else:
        view = np.zeros(arr.shape, dtype=np.uint8)
    stream = io.BytesIO()
    Image.fromarray(view, mode="L").save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


@router.post("/jpeg-battle")
def jpeg_battle(
    file: UploadFile = File(..., description="Source image to compare"),
    target_size_bytes: int = Form(..., ge=128, le=10 * 1024 * 1024),
    wavelet: str = Form("db2"),
):
    """Return FFmpeg JPEG/JPEG 2000 metrics and base64 PNGs for DWT subbands."""
    data, (width, height) = read_image(file)
    try:
        with Image.open(io.BytesIO(data)) as source:
            gray = np.asarray(source.convert("L"), dtype=np.float32)
        codec = DWTCodec(wavelet=wavelet)
        ll, (lh, hl, hh) = codec.encode(gray)
        reconstructed = codec.decode((ll, (lh, hl, hh)))[:height, :width]
        battle = ffmpeg_client.battle(data, target_size_bytes)
        # Preserve the seminar's own JPEG implementation as a reference result.
        mini_jpeg_reference = None
        if width * height <= 4_000_000:
            mini = JPEG(io.BytesIO(data), quality=50)
            mini.encode()
            mini_decoded = mini.decode()
            mini_psnr = psnr(mini.image, mini_decoded)
            mini_jpeg_reference = {
                "quality": 50,
                "estimated_size_bytes": max(1, (mini.encoded_image_bits() + 7) // 8),
                "psnr_db": None if np.isinf(mini_psnr) else round(float(mini_psnr), 4),
                "note": "Seminar mini-JPEG reference; estimated bitstream size, not used for the FFmpeg equal-size battle."
            }
    except (ValueError, ImageProcessingError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FFmpegUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "filename": file.filename,
        "image": {"width": width, "height": height},
        "dwt": {
            "wavelet": wavelet,
            "subbands": {
                "LL": {"width": int(ll.shape[1]), "height": int(ll.shape[0]), "png_base64": _subband_png(ll)},
                "LH": {"width": int(lh.shape[1]), "height": int(lh.shape[0]), "png_base64": _subband_png(lh)},
                "HL": {"width": int(hl.shape[1]), "height": int(hl.shape[0]), "png_base64": _subband_png(hl)},
                "HH": {"width": int(hh.shape[1]), "height": int(hh.shape[0]), "png_base64": _subband_png(hh)},
            },
            "reconstruction_mae": round(float(np.mean(np.abs(gray - reconstructed))), 6),
        },
        "comparison": battle,
        "seminar_mini_jpeg_reference": mini_jpeg_reference,
    }
