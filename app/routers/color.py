from fastapi import APIRouter

from app.schemas import RGBIn, YUVOut
from services import rgb_to_yuv

router = APIRouter(prefix="/color", tags=["color"])


@router.post("/rgb-to-yuv", response_model=YUVOut)
def rgb_to_yuv_endpoint(pixel: RGBIn):
    """Convert one RGB pixel to YUV (BT.601, limited range)."""
    y, u, v = rgb_to_yuv(pixel.r, pixel.g, pixel.b)
    return YUVOut(y=y, u=u, v=v)
