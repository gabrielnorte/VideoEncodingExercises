from first_seminar import *
import ffmpeg
from pathlib import Path


def main():
    BASE_DIR = Path(__file__).resolve().parent
    MEDIA_DIR = BASE_DIR / "media"
    OUTPUT_DIR = BASE_DIR / "outputs"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    ct = ColorTranslator(MEDIA_DIR / "square.png", width=304, height=304)
    ct.rgb_to_yuv(OUTPUT_DIR / "square.yuv")
    ct.yuv_to_rgb(OUTPUT_DIR / "square.rgb")

    ffmpeg.input(
        str(OUTPUT_DIR / "square.rgb"),
        f="rawvideo",
        pix_fmt="rgb24",
        s="304x304",
    ).output(
        str(OUTPUT_DIR / "square_rgb.mp4"),
        vcodec="libx264",
        pix_fmt="yuv420p",
    ).overwrite_output().run()
    

    dct = DCTTranslator
    res = dct.runlengthencoder([3, 3, 3, 2, 2, 2, 2, 1, 1])
    print(dct.runlengthdecoder(res))

    wavelet = DiscreteWaveletTransform
    wavelet.waveletencoder()


    # JPEG vs JPEG 2000s comparisons
    # Syntax not fully correct, fix later when image is passed from .png to 2D array
    # PSNR
    ffmpeg.input("").filter("psnr")

    #ssim
    ffmpeg.input("").filter("ssim")



    # if JPEG2000 wins… why is the whole world still using JPEG?
    """
    It's mostly a matter of patents, compatibility and commercial use. WHile JPEG2000 provides a better result in terms
    of PSNR and SSIM, it wasn't really compatible with most of the software available, and companies at the moment were not
    willing to adapt to this new format even with its advantages. Patents were also a noticeble issue, and led to different
    entities to use JPEG as normal.
    It's not a matter of quality, politics and power often get in the middle and dictate what most people will end up using
    """


if __name__ == '__main__':
    main()
