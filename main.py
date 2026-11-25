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


if __name__ == '__main__':
    main()
