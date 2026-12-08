# FFmpeg container with an HTTP server inside (exercise 5).
# Same base as the exercise-2 image (Debian + ffmpeg) plus Python for the server.
FROM debian:bookworm-slim

LABEL org.opencontainers.image.title="practice1-ffmpeg-service" \
      org.opencontainers.image.description="Practice 1 FFmpeg HTTP service"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

HEALTHCHECK --interval=10s --timeout=3s --start-period=3s --retries=3 \
    CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"]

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
