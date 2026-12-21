class ImageProcessingError(ValueError):
    """The input is not a usable image, or FFmpeg rejected it."""


class FFmpegUnavailable(RuntimeError):
    """FFmpeg (local binary or the remote FFmpeg service) could not be used."""
