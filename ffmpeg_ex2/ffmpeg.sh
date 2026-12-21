#!/usr/bin/env bash
# Runs the FFmpeg container as if it were a local `ffmpeg` command.
# The current directory is mounted at the SAME absolute path inside the
# container, so absolute paths under it (like the ones in seminar/main.py)
# work unchanged. Run it from the practice_1 folder.
#
# Optional: use the image built from Dockerfile.multistage with
#   FFMPEG_IMAGE=practice1-ffmpeg-built ./ffmpeg/ffmpeg.sh -version
IMAGE="${FFMPEG_IMAGE:-practice1-ffmpeg}"

exec docker run --rm \
    --user "$(id -u):$(id -g)" \
    -v "$PWD":"$PWD" -w "$PWD" \
    "$IMAGE" "$@"