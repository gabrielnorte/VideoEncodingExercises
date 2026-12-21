"""Seminar 1 demo (formerly seminar/main.py). Run from the project root:

    python scripts/seminar1_demo.py

Needs media/square.png (304x304) and the ffmpeg binary.
"""
import sys
from pathlib import Path

import ffmpeg
import numpy as np
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from services import ColorTranslator, DCTTranslator, DiscreteWaveletTransform  # noqa: E402


def main():
    MEDIA_DIR = BASE_DIR / "media"
    OUTPUT_DIR = BASE_DIR / "outputs" / "sem1"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # RGB -> YUV -> RGB, then wrap the raw RGB into an mp4
    ct = ColorTranslator(MEDIA_DIR / "square.png", width=304, height=304)
    ct.rgb_to_yuv(OUTPUT_DIR / "square.yuv")
    ct.yuv_to_rgb(OUTPUT_DIR / "square.rgb")

    ffmpeg.input(
        str(OUTPUT_DIR / "square.rgb"), f="rawvideo", pix_fmt="rgb24", s="304x304",
    ).output(
        str(OUTPUT_DIR / "square_rgb.mp4"), vcodec="libx264", pix_fmt="yuv420p",
    ).overwrite_output().run()

    # Run-length coding example
    res = DCTTranslator.runlengthencoder([3, 3, 3, 2, 2, 2, 2, 1, 1])
    print(DCTTranslator.runlengthdecoder(res))

    # Wavelet sub-bands of the (grayscale) image
    gray = np.asarray(Image.open(MEDIA_DIR / "square.png").convert("L"), dtype=float)
    DiscreteWaveletTransform.waveletencoder(gray, save_path=str(OUTPUT_DIR / "wavelet_subbands.png"))

    # TODO: JPEG vs JPEG 2000 comparison (PSNR / SSIM) once both images are available:
    #   ffmpeg ... -lavfi psnr / -lavfi ssim

    # If JPEG2000 wins... why is the whole world still using JPEG?
    """
    It's mostly a matter of patents, compatibility and commercial use. While JPEG2000 provides a better result in terms
    of PSNR and SSIM, it wasn't really compatible with most of the software available, and companies at the moment were not
    willing to adapt to this new format even with its advantages. Patents were also a noticeable issue, and led to different
    entities to use JPEG as normal.
    It's not a matter of quality, politics and power often get in the middle and dictate what most people will end up using
    """


if __name__ == "__main__":
    main()
