# ---------- ffmpeg-build: FFmpeg with libvmaf and the seminar codecs ----------
FROM python:3.12-slim AS ffmpeg-build

ARG FFMPEG_VERSION=7.1.1
ARG VMAF_VERSION=v3.2.1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        libdav1d-dev \
        libmp3lame-dev \
        libsvtav1enc-dev \
        libvpx-dev \
        libx264-dev \
        libx265-dev \
        meson \
        nasm \
        ninja-build \
        pkg-config \
        yasm \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /tmp/vmaf /tmp/ffmpeg \
    && curl -fsSL "https://github.com/Netflix/vmaf/archive/refs/tags/${VMAF_VERSION}.tar.gz" \
        | tar -xz --strip-components=1 -C /tmp/vmaf \
    && meson setup /tmp/vmaf/libvmaf/build /tmp/vmaf/libvmaf \
        --buildtype release --default-library shared --libdir lib \
    && ninja -C /tmp/vmaf/libvmaf/build \
    && ninja -C /tmp/vmaf/libvmaf/build install \
    && curl -fsSL "https://github.com/FFmpeg/FFmpeg/archive/refs/tags/n${FFMPEG_VERSION}.tar.gz" \
        | tar -xz --strip-components=1 -C /tmp/ffmpeg \
    && cd /tmp/ffmpeg \
    && PKG_CONFIG_PATH=/usr/local/lib/pkgconfig ./configure \
        --prefix=/usr/local \
        --enable-gpl \
        --enable-version3 \
        --enable-shared \
        --disable-static \
        --disable-debug \
        --enable-libvmaf \
        --enable-libdav1d \
        --enable-libx264 \
        --enable-libx265 \
        --enable-libvpx \
        --enable-libsvtav1 \
        --enable-libmp3lame \
    && make -j2 \
    && make install \
    && ldconfig \
    && rm -rf /tmp/vmaf /tmp/ffmpeg

RUN mkdir -p /usr/local/share/libvmaf \
    && curl -fsSL "https://raw.githubusercontent.com/Netflix/vmaf/${VMAF_VERSION}/model/vmaf_v0.6.1.json" \
        -o /usr/local/share/libvmaf/vmaf_v0.6.1.json

# ---------- base: runtime deps + Python deps + code ----------
FROM python:3.12-slim AS base

LABEL org.opencontainers.image.title="practice1-api" \
      org.opencontainers.image.description="Practice 1 FastAPI application"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

# Keep the codec libraries linked by the custom FFmpeg build available at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libmp3lame-dev \
        libdav1d-dev \
        libsvtav1enc-dev \
        libvpx-dev \
        libx264-dev \
        libx265-dev \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ffmpeg-build /usr/local /usr/local
RUN ldconfig

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY services ./services
COPY scripts/check_ffmpeg_capabilities.py ./scripts/check_ffmpeg_capabilities.py
# Seminar 2 / 3 video endpoints (imported by app/main.py)
COPY second_seminar.py third_seminar.py ./

# Fail the image build if required seminar codecs, filters, or libvmaf are absent.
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
