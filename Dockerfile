# ---------- base: system deps + Python deps + code ----------
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg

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

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
