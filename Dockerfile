# ---------- base: system deps + Python deps + code ----------
FROM python:3.12-slim AS base

LABEL org.opencontainers.image.title="practice1-api" \
      org.opencontainers.image.description="Practice 1 FastAPI application"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

# ffmpeg binary is required by services/color.py (ffmpeg-python wrapper)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY services ./services
COPY scripts/check_ffmpeg_capabilities.py ./scripts/check_ffmpeg_capabilities.py
# Seminar 2 / 3 video endpoints (imported by app/main.py)
COPY second_seminar.py third_seminar.py ./

# Fail the image build if any codec/filter required by the S2 exercises is absent.
# Seminar 3 codec encoders and libvmaf are reported as optional capabilities at runtime.
RUN python scripts/check_ffmpeg_capabilities.py

# ---------- test: adds pytest + the tests ----------
FROM base AS test

COPY requirements-dev.txt pytest.ini ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
COPY ffmpeg_ex5/server.py ./ffmpeg_ex5/server.py

CMD ["pytest", "-v", "--cov=app", "--cov=services", "--cov-report=term-missing", "--cov-fail-under=70"]

# ---------- runtime: the API (last stage = default target) ----------
FROM base AS runtime

RUN useradd --system --uid 10001 --no-create-home \
    --shell /usr/sbin/nologin appuser

# Output folder for the seminar 2 / 3 video endpoints. The root filesystem is read-only,
# so docker-compose mounts a volume here (a new volume copies this folder's ownership).
RUN mkdir -p /code/outputs/sem2 /code/outputs/sem3 \
    && chown -R 10001:10001 /code/outputs

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
