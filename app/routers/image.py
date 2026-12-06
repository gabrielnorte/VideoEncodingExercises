from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from app.schemas import Subsampling
from app.uploads import read_image
from services.image import ImageProcessingError, chroma_subsample, resize_image

router = APIRouter(prefix="/image", tags=["image"])

MAX_SIDE = 8192
PNG_RESPONSE = {200: {"content": {"image/png": {}}, "description": "The processed image (PNG)"}}


@router.post("/resize", response_class=Response, responses=PNG_RESPONSE)
def resize(
    file: UploadFile = File(..., description="Image to resize (any format FFmpeg reads)"),
    width: int = Form(..., ge=1, le=MAX_SIDE),
    height: int = Form(..., ge=1, le=MAX_SIDE),
):
    """Resize the uploaded image to width x height and return it as PNG."""
    data, _ = read_image(file)
    try:
        png = resize_image(data, width, height)
    except ImageProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(content=png, media_type="image/png")


@router.post("/chroma", response_class=Response, responses=PNG_RESPONSE)
def chroma(
    file: UploadFile = File(..., description="Image to process"),
    subsampling: Subsampling = Form(..., description="4:4:4, 4:2:2 or 4:2:0"),
):
    """Apply chroma subsampling (RGB -> YUV -> RGB) and return the result as PNG."""
    data, _ = read_image(file)
    try:
        png = chroma_subsample(data, subsampling.value)
    except ImageProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=png, media_type="image/png", headers={"X-Chroma-Subsampling": subsampling.value}
    )
