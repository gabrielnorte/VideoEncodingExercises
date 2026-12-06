import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _encode(data, quality=None, name="img.png"):
    form = {} if quality is None else {"quality": quality}
    return client.post("/jpeg/encode", files={"file": (name, data, "image/png")}, data=form)


def test_response_has_size_and_psnr(gradient_png):
    r = _encode(gradient_png, 50)
    assert r.status_code == 200
    body = r.json()
    assert body["filename"] == "img.png"
    assert (body["width"], body["height"], body["quality"]) == (64, 48, 50)
    assert body["original_size_bytes"] == 64 * 48
    assert body["encoded_size_bits"] > 0
    assert body["encoded_size_bytes"] == -(-body["encoded_size_bits"] // 8)
    assert body["psnr_db"] > 20
    assert body["compression_ratio"] == pytest.approx(
        body["original_size_bytes"] / body["encoded_size_bytes"], abs=0.001
    )


def test_default_quality_is_50(gradient_png):
    assert _encode(gradient_png).json()["quality"] == 50


def test_lower_quality_means_smaller_and_noisier(gradient_png):
    low = _encode(gradient_png, 10).json()
    high = _encode(gradient_png, 90).json()
    assert low["encoded_size_bytes"] < high["encoded_size_bytes"]
    assert low["psnr_db"] < high["psnr_db"]


def test_identical_reconstruction_gives_null_psnr(flat_png):
    r = _encode(flat_png, 90)
    assert r.status_code == 200 and r.json()["psnr_db"] is None


@pytest.mark.parametrize("q", [0, 101, -3])
def test_quality_out_of_range(gradient_png, q):
    assert _encode(gradient_png, q).status_code == 422


def test_rejects_non_image():
    assert _encode(b"not an image", 50).status_code == 415


def test_requires_file():
    assert client.post("/jpeg/encode", data={"quality": 50}).status_code == 422
