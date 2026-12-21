"""Colour-space conversion and resizing of raw images through FFmpeg."""
import ffmpeg


def rgb_to_yuv(r, g, b):
    """Convert one 8-bit RGB pixel to 8-bit YUV (YCbCr).

    BT.601, limited ("TV") range: Y in 16..235, U/V in 16..240. This is the
    default FFmpeg uses for RGB -> yuv444p, so it matches ColorTranslator.rgb_to_yuv.
    """
    y = 16 + (65.481 * r + 128.553 * g + 24.966 * b) / 255
    u = 128 + (-37.797 * r - 74.203 * g + 112.0 * b) / 255
    v = 128 + (112.0 * r - 93.786 * g - 18.214 * b) / 255
    return tuple(int(min(255, max(0, round(c)))) for c in (y, u, v))


class ColorTranslator:
    def __init__(self, img_path, width, height, format="rawvideo", img_color="rgb24"):
        self.img_path = str(img_path)
        self.img_color = img_color
        self.format = format
        self.width = width
        self.height = height

    def rgb_to_yuv(self, output_path):
        output_path = str(output_path)
        (
            ffmpeg
            .input(self.img_path)
            .output(output_path, pix_fmt="yuv444p", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.img_color = "yuv444p"

    def yuv_to_rgb(self, output_path):
        output_path = str(output_path)
        size = f"{self.width}x{self.height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt="yuv444p", s=size, format=self.format)
            .output(output_path, pix_fmt="rgb24", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )

        self.img_path = output_path
        self.img_color = "rgb24"

    def resize(self, output_path, new_width, new_height):
        output_path = str(output_path)
        in_size = f"{self.width}x{self.height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt=self.img_color, s=in_size, format=self.format)
            .filter("scale", new_width, new_height)
            .output(output_path, pix_fmt=self.img_color, frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.width = new_width
        self.height = new_height
