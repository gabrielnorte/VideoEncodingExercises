import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def block():
    """Deterministic 8x8 block with a smooth gradient plus a little noise."""
    rng = np.random.default_rng(0)
    base = np.add.outer(np.arange(8), np.arange(8)) * 8 + 40
    return np.clip(base + rng.integers(-5, 6, (8, 8)), 0, 255).astype(float)


@pytest.fixture
def png_16x16(tmp_path):
    """Small RGB PNG written to a temp folder."""
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 256, (16, 16, 3), dtype=np.uint8)
    path = tmp_path / "img.png"
    Image.fromarray(arr, "RGB").save(path)
    return path


def _png_bytes(array, mode="RGB"):
    import io

    buf = io.BytesIO()
    Image.fromarray(array, mode).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def stripes_png():
    """48x64 image of 1px red/blue vertical stripes: maximum chroma detail."""
    a = np.zeros((48, 64, 3), np.uint8)
    a[:, ::2] = (255, 0, 0)
    a[:, 1::2] = (0, 0, 255)
    return _png_bytes(a)


@pytest.fixture
def gradient_png():
    """64x48 grayscale-ish gradient with a bit of noise (compresses like a photo)."""
    rng = np.random.default_rng(5)
    base = np.add.outer(np.arange(48), np.arange(64)) * 2
    a = np.clip(base + rng.integers(-6, 7, (48, 64)), 0, 255).astype(np.uint8)
    return _png_bytes(a, "L")


@pytest.fixture
def flat_png():
    """Constant mid-gray image: the mini-JPEG reproduces it exactly."""
    return _png_bytes(np.full((16, 16), 128, np.uint8), "L")
