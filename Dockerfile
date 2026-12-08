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

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
