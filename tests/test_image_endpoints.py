import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def _open(response):
    return Image.open(io.BytesIO(response.content))


def _upload(data, name="img.png"):
    return {"file": (name, data, "image/png")}


# ---------------- /image/resize ----------------

def test_resize_returns_png_with_requested_size(stripes_png):
    r = client.post("/image/resize", files=_upload(stripes_png), data={"width": 20, "height": 10})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    img = _open(r)
    assert img.format == "PNG" and img.size == (20, 10)


def test_processed_image_is_streamed_into_history_with_png_name(stripes_png):
    client.delete("/processing-history")
    response = client.post(
        "/image/resize",
        files=_upload(stripes_png),
        data={"width": 20, "height": 10},
    )

    assert response.status_code == 200
    entries = client.get("/processing-history").json()["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["workflow"] == "/image/resize"
    assert entry["filename"].startswith("image-resize_")
    assert entry["filename"].endswith(".png")
    download = client.get(entry["download_url"])
    assert download.status_code == 200
    assert download.content == response.content

    client.delete("/processing-history")


def test_resize_can_upscale(stripes_png):
    r = client.post("/image/resize", files=_upload(stripes_png), data={"width": 200, "height": 100})
    assert _open(r).size == (200, 100)


@pytest.mark.parametrize("w,h", [(0, 10), (10, 0), (-5, 10), (9000, 10)])
def test_resize_rejects_bad_dimensions(stripes_png, w, h):
    r = client.post("/image/resize", files=_upload(stripes_png), data={"width": w, "height": h})
    assert r.status_code == 422


def test_resize_rejects_non_image():
    r = client.post("/image/resize", files=_upload(b"this is not an image", "x.txt"), data={"width": 5, "height": 5})
    assert r.status_code == 415


def test_resize_rejects_empty_file():
    r = client.post("/image/resize", files=_upload(b""), data={"width": 5, "height": 5})
    assert r.status_code == 400


def test_resize_requires_file():
    assert client.post("/image/resize", data={"width": 5, "height": 5}).status_code == 422


# ---------------- /image/chroma ----------------

def _error_vs_original(response, original_png):
    out = np.asarray(_open(response).convert("RGB"), float)
    ref = np.asarray(Image.open(io.BytesIO(original_png)).convert("RGB"), float)
    return np.abs(out - ref).mean()


@pytest.mark.parametrize("mode", ["4:4:4", "4:2:2", "4:2:0"])
def test_chroma_returns_png_same_size(stripes_png, mode):
    r = client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": mode})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.headers["x-chroma-subsampling"] == mode
    assert _open(r).size == (64, 48)


def test_chroma_444_is_nearly_lossless_and_subsampling_loses_detail(stripes_png):
    errors = {
        m: _error_vs_original(
            client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": m}), stripes_png
        )
        for m in ("4:4:4", "4:2:2", "4:2:0")
    }
    assert errors["4:4:4"] < 2
    assert errors["4:2:2"] > 20 and errors["4:2:0"] > 20


def test_chroma_handles_odd_dimensions():
    a = np.random.default_rng(0).integers(0, 256, (31, 45, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "PNG")
    r = client.post("/image/chroma", files=_upload(buf.getvalue()), data={"subsampling": "4:2:0"})
    assert r.status_code == 200 and _open(r).size == (45, 31)


def test_chroma_rejects_unknown_mode(stripes_png):
    r = client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": "4:1:1"})
    assert r.status_code == 422


def test_chroma_rejects_non_image():
    r = client.post("/image/chroma", files=_upload(b"nope"), data={"subsampling": "4:2:0"})
    assert r.status_code == 415
