# Exercise 6 — DWT: JPEG vs JPEG 2000

Run every command from the `practice_1/` project root (the directory containing
`docker-compose.yml`).

## 1. Build and launch both containers

```bash
sudo docker compose down --remove-orphans
sudo docker compose up -d --build
sudo docker compose ps
```

Wait for both services to be healthy/running:

```bash
until curl -fsS http://localhost:8000/health >/dev/null; do sleep 2; done
until curl -fsS http://localhost:8080/health >/dev/null; do sleep 2; done

echo "API:"
curl -sS http://localhost:8000/health
echo
echo "FFmpeg service:"
curl -sS http://localhost:8080/health
echo
```

Expected responses:

```json
{"status":"ok"}
{"status":"ok"}
```

Confirm the FFmpeg binary and JPEG 2000 encoder are available inside the
dedicated FFmpeg container:

```bash
sudo docker compose exec -T ffmpeg ffmpeg -version
sudo docker compose exec -T ffmpeg ffmpeg -hide_banner -encoders | grep -E 'mjpeg|jpeg2000'
curl -sS http://localhost:8000/ffmpeg/version
```

## 2. Create a deterministic test image

This uses only Python's standard library (no host Pillow installation needed).
The noisy image is useful for a low-bitrate codec comparison.

```bash
mkdir -p outputs/ex6

python3 - <<'PY'
import random
from pathlib import Path

rng = random.Random(42)
width = height = 256
pixels = bytes(rng.randrange(256) for _ in range(width * height * 3))
Path("outputs/ex6/test_noise.ppm").write_bytes(
    f"P6\n{width} {height}\n255\n".encode("ascii") + pixels
)
print("Created outputs/ex6/test_noise.ppm")
PY

file outputs/ex6/test_noise.ppm
```

## 3. Call the new endpoint

The endpoint accepts a multipart image and a target size in bytes. Use 30,000
bytes for this test image:

```bash
curl --fail-with-body -sS \
  -X POST http://localhost:8000/dwt/jpeg-battle \
  -F "file=@outputs/ex6/test_noise.ppm" \
  -F "target_size_bytes=30000" \
  -F "wavelet=db2" \
  -o outputs/ex6/battle.json

python3 -m json.tool outputs/ex6/battle.json
```

The response JSON contains:

- `comparison.codecs.jpeg`: actual file size, selected FFmpeg qscale, PSNR and SSIM.
- `comparison.codecs.jpeg2000`: actual file size, selected JPEG 2000 layer rate, PSNR and SSIM.
- `dwt.subbands.LL`, `LH`, `HL`, `HH`: dimensions and base64-encoded PNGs.
- `seminar_mini_jpeg_reference`: result from the existing `services/jpeg.py`
  implementation (its bitstream size is an estimate, not the FFmpeg battle size).
- `artifact_notes`: short explanation of blocking versus ringing/blur.

If `jq` is installed, print a compact metrics report:

```bash
jq '{
  target_size_bytes: .comparison.target_size_bytes,
  jpeg: .comparison.codecs.jpeg,
  jpeg2000: .comparison.codecs.jpeg2000,
  mini_jpeg_reference: .seminar_mini_jpeg_reference
}' outputs/ex6/battle.json
```

## 4. Extract and inspect the four DWT subbands

Each subband is returned as a base64-encoded grayscale PNG:

```bash
for band in LL LH HL HH; do
  python3 - "$band" <<'PY'
import base64, json, sys
from pathlib import Path

band = sys.argv[1]
body = json.loads(Path("outputs/ex6/battle.json").read_text())
encoded = body["dwt"]["subbands"][band]["png_base64"]
Path(f"outputs/ex6/subband_{band}.png").write_bytes(base64.b64decode(encoded))
print(f"Wrote outputs/ex6/subband_{band}.png")
PY
done

ls -lh outputs/ex6/subband_*.png
```

Open the four PNG files with your image viewer. LL is the low-frequency
approximation; LH, HL and HH contain directional detail information.

## 5. Verify the JSON and metrics automatically

```bash
python3 - <<'PY'
import json
from pathlib import Path

body = json.loads(Path("outputs/ex6/battle.json").read_text())
assert set(body["dwt"]["subbands"]) == {"LL", "LH", "HL", "HH"}
for codec in ("jpeg", "jpeg2000"):
    result = body["comparison"]["codecs"][codec]
    assert result["size_bytes"] > 0
    assert "psnr_db" in result
    assert result["ssim"] is not None
    print(
        f"PASS {codec}: {result['size_bytes']} bytes, "
        f"PSNR={result['psnr_db']} dB, SSIM={result['ssim']}"
    )
print("PASS: DWT bands and both codec metric sets are present")
PY
```

The two encoded sizes are selected independently to get as close as possible
to the requested target. A codec may have a minimum achievable size for a
particular image, so exact equality is not guaranteed. The response reports
`size_delta_bytes` for each codec; use those actual sizes when documenting how
closely the target was matched. PSNR is `null` when the decoded image is
lossless-identical to the source.

## 6. Run the full automated test suite in Docker

```bash
sudo docker build --target test -t practice1-test .
sudo docker run --rm practice1-test
```

The new integration test starts the actual FFmpeg HTTP handler and calls the
API route through it. The suite also includes the existing Exercise 1–5 tests.

## 7. Inspect logs and stop the stack

```bash
sudo docker compose logs --tail=100 api
sudo docker compose logs --tail=100 ffmpeg
sudo docker compose down
```

## Endpoint summary

- `GET /health`
- `GET /ffmpeg/version`
- `POST /dwt/jpeg-battle`
  - `file`: uploaded image
  - `target_size_bytes`: integer from 128 to 10,485,760
  - `wavelet`: optional PyWavelets wavelet name; defaults to `db2`

Interactive API documentation: `http://localhost:8000/docs`.
