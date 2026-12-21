import numpy as np
from PIL import Image

from services import JPEG


def _make_gray(tmp_path, h, w):
    rng = np.random.default_rng(2)
    base = np.add.outer(np.arange(h), np.arange(w)) % 256
    arr = np.clip(base + rng.integers(-3, 4, (h, w)), 0, 255).astype(np.uint8)
    path = tmp_path / "gray.png"
    Image.fromarray(arr, "L").save(path)
    return path, arr


def test_padding_and_block_grid(tmp_path):
    path, _ = _make_gray(tmp_path, 20, 30)  # not multiples of 8
    jpeg = JPEG(path, quality=50)
    assert jpeg.padded_image.shape == (24, 32)
    assert (jpeg.rows, jpeg.cols) == (3, 4)


def test_encode_decode_keeps_shape_and_is_close(tmp_path):
    path, original = _make_gray(tmp_path, 20, 30)
    jpeg = JPEG(path, quality=95)
    jpeg.encode()
    out = jpeg.decode()
    assert out.shape == original.shape and out.dtype == np.uint8
    assert np.abs(out.astype(int) - original.astype(int)).mean() < 10


def test_compressed_size_shrinks_with_lower_quality(tmp_path):
    path, _ = _make_gray(tmp_path, 32, 32)
    sizes = {}
    for q in (10, 90):
        j = JPEG(path, quality=q)
        j.encode()
        sizes[q] = j.encoded_image_bits()
    assert 0 < sizes[10] < sizes[90]
