import io
import math

from fastapi import APIRouter, File, Form, UploadFile

from app.schemas import JpegEncodeOut
from app.uploads import MAX_PIXELS_JPEG, read_image
from services import JPEG
from services.metrics import psnr

router = APIRouter(prefix="/jpeg", tags=["jpeg"])


@router.post("/encode", response_model=JpegEncodeOut)
def encode(
    file: UploadFile = File(..., description="Image to compress (converted to grayscale)"),
    quality: int = Form(50, ge=1, le=100, description="1 (worst) - 100 (best)"),
):
    """Run the mini-JPEG (8x8 DCT + quantisation + zig-zag + RLE) and report size and PSNR."""
    data, (width, height) = read_image(file, max_pixels=MAX_PIXELS_JPEG)

    codec = JPEG(io.BytesIO(data), quality)
    codec.encode()
    decoded = codec.decode()

    bits = codec.encoded_image_bits()
    size_bytes = max(1, math.ceil(bits / 8))
    original_bytes = width * height
    value = psnr(codec.image, decoded)

    return JpegEncodeOut(
        filename=file.filename,
        width=width,
        height=height,
        quality=quality,
        original_size_bytes=original_bytes,
        encoded_size_bits=bits,
        encoded_size_bytes=size_bytes,
        compression_ratio=round(original_bytes / size_bytes, 3),
        psnr_db=None if math.isinf(value) else round(value, 2),
    )
