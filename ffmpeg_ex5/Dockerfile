# FFmpeg container with an HTTP server inside (exercise 5).
# Same base as the exercise-2 image (Debian + ffmpeg) plus Python for the server.
FROM debian:bookworm-slim

ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --no-create-home ffmpegsvc

WORKDIR /app
COPY server.py .

USER ffmpegsvc
EXPOSE 8080

# The ffmpeg binary is still available: `docker compose exec ffmpeg ffmpeg -version`
CMD ["python3", "/app/server.py"]
