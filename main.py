from first_seminar import *
import ffmpeg

def main():
    base = "/Users/pepe/PycharmProjects/VideoEncodingExercises/media"
    ct = ColorTranslator(base + "/square.png", width=304, height=304)
    ct.rgb_to_yuv(base + "/square.yuv")
    ct.yuv_to_rgb(base + "/square.rgb")

    video = (
        ffmpeg.input(base + "/square.rgb", f="rawvideo", pix_fmt="rgb24", s="304x304")
        .output("square_rgb.mp4", vcodec="libx264", pix_fmt="yuv420p")
        .overwrite_output()
        .run()
    )


if __name__ == '__main__':
    main()

