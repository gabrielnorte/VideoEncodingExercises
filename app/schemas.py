from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RGBIn(BaseModel):
    r: int = Field(..., ge=0, le=255, description="Red, 0-255")
    g: int = Field(..., ge=0, le=255, description="Green, 0-255")
    b: int = Field(..., ge=0, le=255, description="Blue, 0-255")

    model_config = {"json_schema_extra": {"examples": [{"r": 255, "g": 0, "b": 0}]}}


class YUVOut(BaseModel):
    y: int = Field(..., description="Luma (16-235)")
    u: int = Field(..., description="Cb chroma (16-240)")
    v: int = Field(..., description="Cr chroma (16-240)")
    standard: str = "BT.601 limited range"


class Subsampling(str, Enum):
    yuv444 = "4:4:4"
    yuv422 = "4:2:2"
    yuv420 = "4:2:0"


class JpegEncodeOut(BaseModel):
    filename: Optional[str]
    width: int
    height: int
    quality: int
    original_size_bytes: int = Field(..., description="Raw 8-bit grayscale size (width*height)")
    encoded_size_bits: int = Field(..., description="Estimated size of the DCT+RLE data, in bits")
    encoded_size_bytes: int
    compression_ratio: float = Field(..., description="original_size_bytes / encoded_size_bytes")
    psnr_db: Optional[float] = Field(
        ..., description="PSNR of the decoded image vs the grayscale original; null if identical"
    )
