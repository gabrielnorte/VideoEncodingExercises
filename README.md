# Practice 1 — Image Processing API + FFmpeg Service

This repository contains the Seminar 1 image-processing code, a FastAPI application, and a dedicated FFmpeg container. The normal workflow is to start both containers with Docker Compose. The API sends image-processing requests to the FFmpeg container over HTTP; the two containers do **not** share a filesystem for image exchange.

## 1. What runs where

- **API container (`api`, port 8000):** FastAPI routes, request validation, Seminar 1 Python services, and the HTTP client used to call FFmpeg.
- **FFmpeg container (`ffmpeg`, port 8080):** FFmpeg plus a small Python HTTP server (`ffmpeg_ex5/server.py`). It accepts image bytes over HTTP and returns PNG bytes or codec-comparison JSON.
- **Compose network:** Docker Compose provides service-name DNS. From the API container, the FFmpeg server is reachable at `http://ffmpeg:8080`. `localhost` inside the API container would refer to the API container itself, not the FFmpeg container.

The API's `POST /image/resize` and `POST /image/chroma` routes use the remote FFmpeg HTTP service when `FFMPEG_URL` is configured. The `POST /dwt/jpeg-battle` route also requires the remote FFmpeg service for its JPEG/JPEG 2000 comparison. The RGB-to-YUV and mini-JPEG endpoints use the Seminar 1 Python implementation in the API container.

## Seminar 2 / 3 video endpoints (merged from `main`)

The video exercises from `second_seminar.py` and `third_seminar.py` are served by the same API container
(`api`, port 8000). They use the FFmpeg binary installed in the API image and are listed in Swagger
(`http://localhost:8000/docs`) under **seminar 2 - video** and **seminar 3 - codecs**. All of them take a
multipart `file` upload.

The browser dashboard is served by the API at `http://localhost:8000/`. It provides a GUI for the video,
codec, ladder/DASH, image, color, JPEG, and DWT endpoints without adding a separate frontend service.
Video and image uploads show transfer progress; after upload, an indeterminate indicator is used while
FFmpeg works because the existing synchronous processing endpoints do not expose encoding progress.

| Exercise | Endpoint | Returns |
|---|---|---|
| Resolution change | `POST /resolution` (`width`, `height`) | video + `X-FFprobe-JSON` header |
| Chroma subsampling change | `POST /chroma-subsample` (`pixel_format`: yuv420p / yuv422p / yuv444p) | video + `X-FFprobe-JSON` header |
| Video information | `POST /video-info` | JSON: codec, profile/level, bitrate, FPS, pixel format, resolution, duration, frame count and streams |
| BBB container (video + AAC mono + MP3 stereo + AC-3) | `POST /package-bbb` | 20 s MP4 |
| Tracks and codecs of an MP4 | `POST /track-counter` | JSON |
| Macroblocks + motion vectors | `POST /macroblocks-motion-vectors` | video |
| YUV histogram | `POST /yuv-histogram` | video |
| Frame type sequence (I/P/B) | `POST /encode-bbb` (`g`, `bf`) | JSON with frame sizes and a download URL |
| Download GOP-encoded video | `GET /encoded-video/{filename}` | MP4 video |
| FFmpeg capabilities | `GET /video-capabilities` | JSON showing encoders and filters available in the API container |
| Codec conversion (VP8, VP9, H.265, AV1) | `POST /convert-codec` | video (when its encoder is available) |
| Codec comparison (size, time, quality) | `POST /compare-codecs` | JSON (uses VMAF when available, otherwise PSNR; requires all four encoders) |

Example: `curl -F file=@media/BigBuckBunny_320x180.mp4 http://localhost:8000/track-counter`

Exercise 4 has its own JSON endpoint:

```bash
curl -F file=@input.mp4 http://localhost:8000/video-info
```

The GOP endpoint returns `encoded_video_url`; retrieve the encoded MP4 with `curl -o encoded.mp4
http://localhost:8000<encoded_video_url>`. The download route only accepts generated filenames from the Seminar 2 output directory.

Check the FFmpeg binary inside the running API container with `curl -sS http://localhost:8000/video-capabilities`. The
The API image builds a pinned FFmpeg with `libvmaf` and the VP8/VP9/H.265/AV1 encoders; the Docker build fails
if a core S2 feature or the VMAF filter is missing. `/convert-codec` returns HTTP 503 if its selected encoder is
unavailable, and `/compare-codecs` uses PSNR as a fallback only when running against a custom FFmpeg build that
lacks VMAF. In the Docker image, codec comparisons use VMAF.

The generated videos are written to `/code/outputs/sem2` and `/code/outputs/sem3` inside the API container, which
is a named volume (`video_outputs`) because the container's root filesystem is read-only. Copy them to the host with
`docker compose cp api:/code/outputs ./outputs_docker`. Without Docker the files still go to `outputs/sem2` and
`outputs/sem3`; set `VIDEO_OUTPUT_ROOT` to change the root folder. `uvicorn second_seminar:app` and
`uvicorn third_seminar:app` still work as standalone apps.

## 2. Architecture

The following diagram maps the project folders and main files to their Docker roles and request paths.

```mermaid
flowchart TB
    Client["User / curl / Swagger UI"]

    subgraph Compose["Docker Compose project"]
      direction LR

      subgraph API["api container — practice1-api :8000"]
        direction TB
        Uvicorn["Uvicorn"]
        FastAPI["app/main.py<br/>FastAPI application"]
        Routers["app/routers<br/>health · color · image<br/>jpeg · ffmpeg · dwt_battle"]
        Schemas["app/schemas.py<br/>app/uploads.py"]
        Services["services/"]
        Color["color.py<br/>RGB → YUV"]
        Image["image.py<br/>resize / chroma"]
        DCT["dct.py<br/>DCT · quantisation<br/>zig-zag · RLE"]
        JPEG["jpeg.py<br/>mini-JPEG"]
        Wavelet["wavelet.py<br/>2-D wavelet transform"]
        DWT["dwt.py<br/>DWTCodec + subbands"]
        Metrics["metrics.py<br/>MSE / PSNR"]
        ClientHTTP["ffmpeg_client.py<br/>HTTP client"]
        Errors["errors.py"]
        Tests["tests/<br/>pytest suite"]
        Uvicorn --> FastAPI --> Routers
        Routers --> Schemas
        Routers --> Services
        Services --> Color
        Services --> Image
        Services --> DCT --> JPEG
        Services --> Wavelet --> DWT
        Services --> Metrics
        Services --> ClientHTTP
        Services --> Errors
        Tests -. "tests API + services" .-> FastAPI
        Tests -. "tests algorithms" .-> Services
      end

      subgraph FFMPEG["ffmpeg container — practice1-ffmpeg-service :8080"]
        direction TB
        HTTP["ffmpeg_ex5/server.py<br/>ThreadingHTTPServer"]
        Binary["FFmpeg + ffprobe binaries"]
        HTTP --> Binary
      end

      ComposeNet[("Compose network<br/>service DNS: ffmpeg")]
      ClientHTTP -->|"HTTP POST image bytes / HTTP GET version"| ComposeNet
      ComposeNet -->|"http://ffmpeg:8080"| HTTP
      HTTP -->|"PNG bytes or JSON metrics"| ComposeNet
      ComposeNet -->|"HTTP response"| ClientHTTP
    end

    Client -->|"HTTP :8000"| Uvicorn

    subgraph Host["Project files on host"]
      DockerAPI["Dockerfile<br/>base → runtime / test"]
      DockerFF["ffmpeg_ex5/Dockerfile"]
      ComposeFile["docker-compose.yml"]
      SeminarDemo["scripts/seminar1_demo.py"]
      Media["media/ · outputs/"]
      OldFF["ffmpeg_ex2/<br/>standalone exercise image"]
    end
    DockerAPI -. "builds API image" .-> API
    DockerFF -. "builds FFmpeg image" .-> FFMPEG
    ComposeFile -. "starts services" .-> API
    ComposeFile -. "starts services" .-> FFMPEG
    SeminarDemo -. "uses services" .-> Services
    Media -. "sample inputs / generated outputs" .-> Client
```



## 3. Repository layout

```text
practice_1/
├── app/
│   ├── main.py                    # FastAPI app and router registration
│   ├── schemas.py                 # Pydantic request/response models
│   ├── uploads.py                 # Image validation and upload limits
│   └── routers/
│       ├── __init__.py
│       ├── health.py              # GET /health
│       ├── color.py               # POST /color/rgb-to-yuv
│       ├── image.py               # POST /image/resize, /image/chroma
│       ├── jpeg.py                # POST /jpeg/encode
│       ├── ffmpeg.py              # GET /ffmpeg/version
│       └── dwt_battle.py          # POST /dwt/jpeg-battle
├── services/
│   ├── __init__.py                # Public service exports
│   ├── color.py                   # ColorTranslator and rgb_to_yuv()
│   ├── image.py                   # Local FFmpeg image operations / remote dispatch
│   ├── dct.py                     # DCT, quantisation, zig-zag and run-length coding
│   ├── jpeg.py                    # Seminar mini-JPEG implementation
│   ├── wavelet.py                 # DiscreteWaveletTransform
│   ├── dwt.py                     # DWTCodec and LL/LH/HL/HH coefficients
│   ├── metrics.py                 # MSE and PSNR helpers
│   ├── ffmpeg_client.py            # HTTP client for the FFmpeg service
│   └── errors.py                  # Shared processing/service exceptions
├── tests/
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_color.py
│   ├── test_color_endpoint.py
│   ├── test_dct.py
│   ├── test_jpeg.py
│   ├── test_jpeg_endpoint.py
│   ├── test_wavelet.py
│   ├── test_metrics.py
│   ├── test_image_endpoints.py
│   ├── test_ffmpeg_service.py
│   └── test_dwt_battle.py
├── ffmpeg_ex5/
│   ├── Dockerfile                  # FFmpeg + Python HTTP server image
│   └── server.py                   # HTTP interface to FFmpeg
├── ffmpeg_ex2/                     # Earlier standalone FFmpeg exercise
├── scripts/seminar1_demo.py        # Seminar 1 demonstration script
├── media/square.png                # Sample image used by examples
├── outputs/                        # Existing exercise outputs
├── Dockerfile                      # API base, test and runtime stages
├── docker-compose.yml              # API + FFmpeg orchestration
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── ex3_testing_shell.md
├── ex4_shell.md
├── ex5_shell.md
├── ex6_shell.md
├── ex7_shell.md
└── README
```

`ffmpeg_ex2/` is retained as the earlier standalone FFmpeg exercise. The Compose FFmpeg service is built from `ffmpeg_ex5/`.

## 4. Requirements

Install the following on the host:

- Docker Engine
- Docker Compose v2 (`docker compose`, with a space)
- `curl`

Check the installation:

```bash
docker --version
docker compose version
```

On Linux, if Docker reports permission denied for `/var/run/docker.sock`, either prefix Docker commands with `sudo` (as below) or configure Docker group access. Membership in the `docker` group grants root-equivalent privileges.

## 5. Build and start both containers

Run all commands from the project root — the directory containing `docker-compose.yml`.

```bash
# Stop any previous version of this Compose project.
sudo docker compose down --remove-orphans

# Build both images and start the FFmpeg and API services in the background.
sudo docker compose up -d --build

# Inspect service state.
sudo docker compose ps
```

Compose starts the `ffmpeg` service first. Its health check polls `http://127.0.0.1:8080/health`; the API service has `depends_on: condition: service_healthy`, so the API is started only after the FFmpeg HTTP server is healthy.

Wait until both HTTP endpoints respond:

```bash
until curl -fsS http://localhost:8080/health >/dev/null; do sleep 2; done
until curl -fsS http://localhost:8000/health >/dev/null; do sleep 2; done

echo "FFmpeg service:"
curl -fsS http://localhost:8080/health
echo

echo "API:"
curl -fsS http://localhost:8000/health
echo
```

Expected health response from each service:

```json
{"status":"ok"}
```

### How the containers communicate

The `api` service in `docker-compose.yml` sets:

```yaml
environment:
  FFMPEG_URL: http://ffmpeg:8080
```

`ffmpeg` is the Compose service name, resolved by Docker's internal DNS on the Compose network. The API's `services/ffmpeg_client.py` sends HTTP requests to that address. Uploaded image bytes are sent in the HTTP request body (`application/octet-stream`); processed PNG bytes or JSON are returned in the HTTP response.

Port mappings are:

- `localhost:8000` → API container port `8000`
- `127.0.0.1:8080` → FFmpeg container port `8080`

The API-to-FFmpeg call uses `http://ffmpeg:8080`, **not** `http://localhost:8080`. Port 8080 is published on the host so you can test the FFmpeg service directly; the API does not need the published host port.

## 6. API endpoints — curl examples

All examples below assume both Compose services are running and that you are in the project root. The sample input image is `media/square.png`.

### 6.1 `GET /health`

Check that the API is responding:

```bash
curl -i http://localhost:8000/health
```

Expected body:

```json
{"status":"ok"}
```

### 6.2 `POST /color/rgb-to-yuv`

Convert one RGB pixel using BT.601 limited-range conversion. This route uses the Python service and does not call the FFmpeg container.

```bash
curl -sS -X POST http://localhost:8000/color/rgb-to-yuv \
  -H "Content-Type: application/json" \
  -d '{"r":255,"g":0,"b":0}'
echo
```

Request fields: `r`, `g`, and `b`, each an integer from `0` to `255`. The JSON response contains `y`, `u`, `v`, and the conversion standard.

### 6.3 `POST /image/resize`

Upload an image and request exact output dimensions. The API forwards the image to the FFmpeg HTTP service and returns a PNG.

```bash
mkdir -p outputs/curl

curl -fSs -X POST http://localhost:8000/image/resize \
  -F "file=@media/square.png" \
  -F "width=160" \
  -F "height=120" \
  -D outputs/curl/resize_headers.txt \
  -o outputs/curl/resized.png

file outputs/curl/resized.png
grep -iE '^(HTTP/|content-type:|x-ffmpeg-backend:)' outputs/curl/resize_headers.txt
```

Form fields:

- `file`: image upload
- `width`: integer from `1` to `8192`
- `height`: integer from `1` to `8192`

The response is `image/png`. The `X-FFmpeg-Backend` response header should be `remote` when Compose has configured the FFmpeg service.

### 6.4 `POST /image/chroma`

Convert through YUV using one of the supported chroma-subsampling modes, then return the RGB result as PNG. The API forwards the operation to the FFmpeg HTTP service.

```bash
for mode in 4:4:4 4:2:2 4:2:0; do
  name="${mode//:/}"
  curl -fSs -X POST http://localhost:8000/image/chroma \
    -F "file=@media/square.png" \
    -F "subsampling=$mode" \
    -o "outputs/curl/chroma_${name}.png"
  file "outputs/curl/chroma_${name}.png"
done
```

Form fields:

- `file`: image upload
- `subsampling`: exactly one of `4:4:4`, `4:2:2`, or `4:2:0`

The response is `image/png`. Response headers include `X-Chroma-Subsampling` and `X-FFmpeg-Backend`.

### 6.5 `POST /jpeg/encode`

Run the Seminar 1 mini-JPEG implementation (8×8 DCT blocks, quantisation, zig-zag and run-length encoding). This route runs in the API container; it does not call the remote FFmpeg service.

```bash
curl -sS -X POST http://localhost:8000/jpeg/encode \
  -F "file=@media/square.png" \
  -F "quality=50"
echo
```

Form fields:

- `file`: image upload
- `quality`: integer from `1` to `100` (default `50`)

The JSON response reports the original grayscale size, estimated encoded bitstream size, compression ratio and PSNR. `encoded_size_bytes` is calculated from the mini-codec's bit counter; it is **not** the size of an FFmpeg-generated `.jpg` file. `psnr_db` is `null` if the reconstruction is identical to the grayscale input.

### 6.6 `GET /ffmpeg/version`

Ask the FFmpeg backend for its version through the API:

```bash
curl -sS http://localhost:8000/ffmpeg/version
echo
```

With Docker Compose, the response identifies the backend as `remote` and reports the service URL `http://ffmpeg:8080`.

### 6.7 `POST /dwt/jpeg-battle`

Run a DWT analysis and compare FFmpeg JPEG and JPEG 2000 encodings against a requested target size. The API computes the DWT subbands (LL, LH, HL, HH), then calls the FFmpeg container's `/battle` HTTP endpoint. The JSON includes each codec's actual size, PSNR and SSIM, subband PNGs encoded as base64, and the Seminar mini-JPEG reference when the image is within its pixel limit.

```bash
curl -fSs -X POST http://localhost:8000/dwt/jpeg-battle \
  -F "file=@media/square.png" \
  -F "target_size_bytes=10000" \
  -F "wavelet=db2" \
  -o outputs/curl/dwt_jpeg_battle.json

python3 -m json.tool outputs/curl/dwt_jpeg_battle.json
```

Form fields:

- `file`: image upload
- `target_size_bytes`: integer from `128` to `10485760`
- `wavelet`: optional PyWavelets wavelet name; defaults to `db2`

The target is a size goal, not a guarantee that each codec can create a file of exactly that size. Check `comparison.codecs.jpeg.size_bytes`, `comparison.codecs.jpeg2000.size_bytes`, and each `size_delta_bytes`.

To extract the four subband images from the response:

```bash
python3 - <<'PY'
import base64
import json
from pathlib import Path

result = json.loads(Path("outputs/curl/dwt_jpeg_battle.json").read_text())
for band, values in result["dwt"]["subbands"].items():
    path = Path(f"outputs/curl/subband_{band}.png")
    path.write_bytes(base64.b64decode(values["png_base64"]))
    print(f"Wrote {path}")
PY
```

## 7. FFmpeg HTTP service endpoints (direct checks)

These routes belong to `ffmpeg_ex5/server.py`, not to FastAPI. They are exposed on host port `8080` for diagnostics. The API normally calls them internally using the Compose DNS name `ffmpeg`.

### `GET /health`

```bash
curl -i http://localhost:8080/health
```

### `GET /version`

```bash
curl -sS http://localhost:8080/version | head -n 2
```

### `POST /resize?width=W&height=H`

The request body is the raw image bytes. The response is PNG:

```bash
curl -fSs -X POST \
  "http://localhost:8080/resize?width=160&height=120" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @media/square.png \
  -o outputs/curl/direct_ffmpeg_resize.png
```

### `POST /chroma?subsampling=MODE`

`MODE` must be `4:4:4`, `4:2:2`, or `4:2:0`. The response is PNG:

```bash
curl -fSs -X POST \
  "http://localhost:8080/chroma?subsampling=4:2:0" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @media/square.png \
  -o outputs/curl/direct_ffmpeg_chroma.png
```

### `POST /battle?target_size_bytes=N`

The response is JSON with JPEG/JPEG 2000 sizes, PSNR and SSIM:

```bash
curl -fSs -X POST \
  "http://localhost:8080/battle?target_size_bytes=10000" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @media/square.png \
  | python3 -m json.tool
```

## 8. Run the automated tests

The Compose file defines a `test` service under the `test` profile. It builds the `test` stage of the root `Dockerfile`, installs `requirements-dev.txt`, copies the tests and runs pytest with coverage.

```bash
sudo docker compose --profile test run --rm --build test
```

Alternatively, build and run the test image directly:

```bash
sudo docker build --target test -t practice1-test .
sudo docker run --rm practice1-test
```

The test image runs:

```bash
pytest -v --cov=app --cov=services --cov-report=term-missing --cov-fail-under=70
```

## 9. Interactive API documentation

FastAPI serves the OpenAPI documentation while the API container is running:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## 10. Logs, stop and clean up

```bash
# Follow or inspect service logs.
sudo docker compose logs -f api
sudo docker compose logs -f ffmpeg

# Stop and remove the Compose containers and network.
sudo docker compose down

# Also remove images built by this Compose project (optional).
sudo docker compose down --rmi local
```

## 11. Run the Seminar 1 demo without the API

`scripts/seminar1_demo.py` is the retained Seminar 1 demonstration script. To run it directly, create a Python environment, install the project dependencies, and make sure FFmpeg is installed on the host:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/seminar1_demo.py
```

The script writes its generated files under `outputs/sem1/`. The containerized API workflow does not require running this demonstration script first.

# Opening Frontend
Initialize docker with `docker compose up --build` and open http://localhost:8000/. If the docker container is properly initialized, this will direct the user to the actual front end