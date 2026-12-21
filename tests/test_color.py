import shutil

import pytest

from services import ColorTranslator

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_rgb_yuv_rgb_roundtrip_sizes(png_16x16, tmp_path):
    ct = ColorTranslator(png_16x16, width=16, height=16)

    ct.rgb_to_yuv(tmp_path / "img.yuv")
    assert ct.img_color == "yuv444p"
    assert (tmp_path / "img.yuv").stat().st_size == 16 * 16 * 3  # 3 planes, 1 byte each

    ct.yuv_to_rgb(tmp_path / "img.rgb")
    assert ct.img_color == "rgb24"
    assert (tmp_path / "img.rgb").stat().st_size == 16 * 16 * 3


def test_resize_changes_dimensions(png_16x16, tmp_path):
    ct = ColorTranslator(png_16x16, width=16, height=16)
    ct.rgb_to_yuv(tmp_path / "img.yuv")
    ct.resize(tmp_path / "small.yuv", 8, 8)
    assert (ct.width, ct.height) == (8, 8)
    assert (tmp_path / "small.yuv").stat().st_size == 8 * 8 * 3
