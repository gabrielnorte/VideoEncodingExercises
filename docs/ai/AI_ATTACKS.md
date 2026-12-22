# AI_ATTACKS.md — API and image-processing attack notes

**Reviewed:** 2026-12-08  
**Scope:** `app/`, `services/`, `ffmpeg_ex5/server.py`, and `docker-compose.yml`. No application code was changed.

## Findings

### 1. Truncated image causes HTTP 500 — worked

**Attack:** Upload a PNG containing a valid PNG signature/IHDR header but with its image-data (`IDAT`) chunk removed.

**Result:** `/jpeg/encode` and `/dwt/jpeg-battle` return **500 Internal Server Error**. `/image/resize` handles the same file more cleanly and returns **422**. Random non-image bytes are rejected with **415**.

**Why:** `read_image()` opens the image and reads its dimensions, but does not fully decode/verify it. Later `.convert()` calls in the JPEG and DWT routes can raise a Pillow exception that is not caught.

**Fixable:** Yes. Fully verify/decode uploads in the shared validation helper, catch Pillow decode errors at every route boundary, and return a controlled 415/422 response.

### 2. Resize output can be much larger than the accepted input — worked

**Attack:** Upload a 1×1 PNG and request a 6000×6000 resize.

**Result:** **200 OK**, returning a 6000×6000 PNG (36 million output pixels). The input-pixel limit is 16 million, but the resize route limits width and height independently; it does not limit their product. An 8192×8192 request was rejected by the local FFmpeg build, but 6000×6000 succeeded.

**Fixable:** Yes. Enforce an explicit maximum output pixel count (`width * height`) in both the API and FFmpeg service, in addition to the per-side limits.

### 3. Direct FFmpeg service bypasses the API pixel limit — worked

**Attack:** Send a valid 5000×5000 PNG (25 million pixels, about 73 KB) directly to the FFmpeg service's `/resize` endpoint, asking for a 1×1 output.

**Result:** The API rejects the same file with **413** (`MAX_PIXELS` is 16 million), but the direct FFmpeg service accepted it and returned **200**. The service checks request-body size (20 MiB) and output side lengths, but does not apply an input pixel limit.

**Reachability:** In the supplied Compose file, the FFmpeg port is published on `127.0.0.1:8080`, so this direct bypass is limited to clients that can reach the host's loopback service. The API container also reaches it over the Compose network.

**Fixable:** Yes. Repeat image-dimension/pixel validation inside `ffmpeg_ex5/server.py`, especially for `/battle`; do not rely solely on validation performed by the API caller.

### 4. JPEG encoding is CPU-expensive at accepted dimensions — worked

**Attack:** Submit noisy PNGs to `/jpeg/encode`.

**Result:** On this test host, a 1024×1024 image (about 1.05 MP) took **4.0 seconds**; a 1500×1500 image (2.25 MP) took **9.46 seconds**. Both were accepted. The endpoint permits up to 4 million pixels and the mini-JPEG implementation performs Python-level work for each 8×8 block. The 4 MP maximum was not run.

**Fixable:** Yes. Lower the JPEG pixel budget, optimize/vectorize block processing, and apply request rate/concurrency limits. Consider an overall request deadline as well as per-process timeouts.

### 5. JPEG/JPEG 2000 battle is a resource amplifier — worked

**Attack:** Send a 32×32 PNG to the FFmpeg service's `/battle` endpoint with `target_size_bytes=128`.

**Result:** The service returned both JPEG and JPEG 2000 results, but one small battle took **7.68 seconds**. The code tries 30 JPEG settings and 24 JPEG 2000 settings before final encodes and metric calculations. `ThreadingHTTPServer` starts a thread per request and has no application-level concurrency semaphore.

**Concurrency check:** 20 simultaneous small `/resize` requests all succeeded in 2.64 seconds. This was not a saturation test. I did **not** send 100 simultaneous battles because each battle launches many FFmpeg subprocesses and that would create avoidable load.

**Additional exposure:** The direct service `/battle` path validates body size and target size, but does not enforce the API's input pixel limit. Its host-published port is loopback-only in the supplied Compose file.

**Fixable:** Yes. Put battle work behind a bounded queue/semaphore, reject excess work with 429/503 and `Retry-After`, impose a total job deadline, limit image pixels inside the FFmpeg service, and restrict access to the service. Compose CPU/memory/PID limits reduce the blast radius but do not provide admission control.

### 6. The 10 MiB upload check happens after multipart parsing — potential resource issue

**Attack:** Submit a multipart upload slightly larger than 10 MiB.

**Result:** The endpoint correctly returns **413**. However, the application-level check is in `read_image()`, which runs after FastAPI/Starlette has parsed the multipart form. In the tested Starlette 0.50.0 environment, file parts are spooled to a temporary file; `max_part_size` applies to non-file fields, not the uploaded file contents. Therefore, the 10 MiB check does not by itself prevent a much larger request body from being parsed/spooled first. Disk-exhaustion under repeated huge uploads was not attempted.

**Fixable:** Yes. Enforce an aggregate request-body limit before multipart parsing (for example, at the reverse proxy/gateway and/or in streaming ASGI middleware), and ensure temporary storage is bounded.

## Checks that did not break the API

| Attempt | Result |
|---|---|
| Random bytes uploaded as an image | Rejected with **415** |
| Upload of 10 MiB + 1 byte | Rejected with **413** |
| Valid 5000×5000 image sent through the API | Rejected with **413** |
| Filename `../../../../etc/passwd` on `/jpeg/encode` | No path access or file write observed; the string was only echoed in the JSON response |
| 20 concurrent small FFmpeg resize requests | All 20 returned **200** |

## Network exposure note

The Compose API port is published as `8000:8000` and the API has no authentication. Docker's default port publishing exposes it on host interfaces, so a client on a reachable network may be able to invoke the expensive endpoints. This was assessed from configuration, not tested from another machine. The FFmpeg debug port is correctly restricted to `127.0.0.1:8080`. **Fixable:** bind the API to `127.0.0.1` for local-only use, or put authentication and network access controls in front of it for shared use.

## Test limitations

Tests used FastAPI's local `TestClient` and a local instance of `ffmpeg_ex5/server.py` with the host's FFmpeg binary; Docker Compose could not be run because Docker was unavailable in the test environment. PyWavelets was not installed, so the actual DWT transform was not load-tested. The malformed-file DWT request failed during Pillow decoding, before the transform would run. Compose resource limits were inspected in the file but not exercised in containers.

