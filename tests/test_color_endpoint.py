import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from services import ColorTranslator, rgb_to_yuv

client = TestClient(app)


@pytest.mark.parametrize(
    "rgb, yuv",
    [
        ((255, 0, 0), (81, 90, 240)),
        ((0, 0, 0), (16, 128, 128)),
        ((255, 255, 255), (235, 128, 128)),
    ],
)
def test_known_colors(rgb, yuv):
    r, g, b = rgb
    response = client.post("/color/rgb-to-yuv", json={"r": r, "g": g, "b": b})
    assert response.status_code == 200
    body = response.json()
    assert (body["y"], body["u"], body["v"]) == yuv


@pytest.mark.parametrize(
    "payload",
    [{"r": 256, "g": 0, "b": 0}, {"r": -1, "g": 0, "b": 0}, {"r": 1, "g": 2}, {"r": "x", "g": 0, "b": 0}, {}],
)
def test_invalid_input_is_rejected(payload):
    assert client.post("/color/rgb-to-yuv", json=payload).status_code == 422


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
@pytest.mark.parametrize("rgb", [(255, 0, 0), (12, 200, 90), (30, 30, 220), (250, 250, 5)])
def test_matches_ffmpeg_conversion(rgb, tmp_path):
    """Our formula must agree with what FFmpeg (ColorTranslator) produces, +-1."""
    png = tmp_path / "px.png"
    Image.new("RGB", (2, 2), rgb).save(png)
    ct = ColorTranslator(png, 2, 2)
    ct.rgb_to_yuv(tmp_path / "px.yuv")
    raw = (tmp_path / "px.yuv").read_bytes()  # planar: 4 Y, 4 U, 4 V
    ffmpeg_yuv = (raw[0], raw[4], raw[8])
    assert all(abs(a - b) <= 1 for a, b in zip(rgb_to_yuv(*rgb), ffmpeg_yuv))
