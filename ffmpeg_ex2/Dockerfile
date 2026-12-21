# Container whose only job is running FFmpeg.
# Usage: docker run --rm practice1-ffmpeg <normal ffmpeg arguments>
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Files are exchanged through mounted volumes
WORKDIR /data

ENTRYPOINT ["ffmpeg"]
CMD ["-version"]