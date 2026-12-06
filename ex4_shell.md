# Exercise 4 – testing the API endpoints

Run everything **in order, in the same terminal** (later sections reuse the files and the `API` variable created earlier). Commands use `sudo docker`; drop `sudo` if your user is in the `docker` group.

Endpoints under test:

| Endpoint | Input | Output |
|---|---|---|
| `POST /color/rgb-to-yuv` | JSON `{"r","g","b"}` | JSON `{"y","u","v"}` |
| `POST /image/resize` | image + `width` + `height` | PNG |
| `POST /image/chroma` | image + `subsampling` (`4:4:4`, `4:2:2`, `4:2:0`) | PNG |
| `POST /jpeg/encode` | image + `quality` (1-100, default 50) | JSON with size and PSNR |

Interactive docs (Swagger) are also available at http://localhost:8000/docs once the container is running.

Output values below come from a real run; numbers such as PSNR may differ slightly on your machine (different FFmpeg build), what must match are the `PASS` lines and HTTP codes.

---

## 0. Build, run and prepare a test image

```bash
# From the project root (the folder that contains the Dockerfile)
sudo docker build -t practice1 .
sudo docker rm -f practice1-api 2>/dev/null
sudo docker run -d --name practice1-api -p 8000:8000 practice1

# Wait until the API answers
until curl -sf http://localhost:8000/health >/dev/null; do sleep 1; done
curl -s http://localhost:8000/health; echo

# Work in a scratch folder for the results
mkdir -p outputs/ex4 && cd outputs/ex4

# Test image: FFmpeg's "testsrc2" pattern (sharp colour edges), generated inside the container
sudo docker exec practice1-api ffmpeg -v error -y -f lavfi -i testsrc2=size=320x240 -frames:v 1 -f image2pipe -c:v png - > test.png
file test.png
```

Expected:

```
{"status":"ok"}
test.png: PNG image data, 320 x 240, 8-bit/color RGB, non-interlaced
```

## 1. `POST /color/rgb-to-yuv` (JSON in, JSON out)

The conversion is BT.601 limited range (Y 16-235, U/V 16-240), the same one FFmpeg uses for RGB → yuv444p. Step 1b checks that by asking FFmpeg itself for the same colours.

```bash
API=http://localhost:8000

# 1a. Pure red
curl -s -X POST $API/color/rgb-to-yuv -H "Content-Type: application/json" -d '{"r":255,"g":0,"b":0}'; echo
# Calls an HTTP POST method sending the JSON {"r":255,"g":0,"b":0} (pure red) so the server can transform it into YUV


# 1b. Compare the API with FFmpeg's own RGB -> yuv444p conversion
# First call turns RGB into YUV from the API (docker server)
# Second call (line 68) transforms it to YUV directly
for rgb in "255 0 0" "0 255 0" "0 0 255" "128 128 128"; do
  set -- $rgb
  hex=$(printf '%02X%02X%02X' $1 $2 $3)
  api=$(curl -s -X POST $API/color/rgb-to-yuv -H "Content-Type: application/json" \
        -d "{\"r\":$1,\"g\":$2,\"b\":$3}" | sed 's/,"standard[^}]*//')
  ff=$(sudo docker exec practice1-api ffmpeg -v error -f lavfi -i "color=c=0x$hex:s=2x2,format=rgb24" \
        -frames:v 1 -pix_fmt yuv444p -f rawvideo - | od -An -tu1 -w12 | awk '{print "y="$1" u="$5" v="$9}')
  echo "RGB($1,$2,$3)  api: $api   ffmpeg: $ff" #Prints the results
done

# 1c. Invalid input must be rejected (expect 422)
curl -s -o /dev/null -w "r=300 -> HTTP %{http_code}\n" -X POST $API/color/rgb-to-yuv \
     -H "Content-Type: application/json" -d '{"r":300,"g":0,"b":0}'
curl -s -o /dev/null -w "missing b -> HTTP %{http_code}\n" -X POST $API/color/rgb-to-yuv \
     -H "Content-Type: application/json" -d '{"r":1,"g":2}'
```

Expected:

```
{"y":81,"u":90,"v":240,"standard":"BT.601 limited range"}
RGB(255,0,0)  api: {"y":81,"u":90,"v":240}   ffmpeg: y=81 u=90 v=240
RGB(0,255,0)  api: {"y":145,"u":54,"v":34}   ffmpeg: y=145 u=54 v=34
RGB(0,0,255)  api: {"y":41,"u":240,"v":110}   ffmpeg: y=41 u=240 v=110
RGB(128,128,128)  api: {"y":126,"u":128,"v":128}   ffmpeg: y=126 u=128 v=128
r=300 -> HTTP 422
missing b -> HTTP 422
```

Pass criteria: every `api:` triple equals the `ffmpeg:` triple, and both invalid requests return 422.

## 2. `POST /image/resize` (image in, image out)

```bash
API=http://localhost:8000

# 2a. Resize 320x240 -> 160x120
curl -s -X POST $API/image/resize -F "file=@test.png" -F width=160 -F height=120 \
     -o resized.png -w "HTTP %{http_code}, %{content_type}\n"
file test.png resized.png
file resized.png | grep -q "160 x 120" && echo "PASS: resized.png is 160x120" || echo "FAIL"

# 2b. Upscale (non-proportional) 320x240 -> 640x100
curl -s -X POST $API/image/resize -F "file=@test.png" -F width=640 -F height=100 -o resized_wide.png
file resized_wide.png

# 2c. Errors: width=0 (422) and a file that is not an image (415)
curl -s -o /dev/null -w "width=0   -> HTTP %{http_code}\n" -X POST $API/image/resize -F "file=@test.png" -F width=0 -F height=10
echo "hello" > fake.txt #Will create a text file with "hello" in it
curl -s -w "  <- HTTP %{http_code}\n" -X POST $API/image/resize -F "file=@fake.txt" -F width=10 -F height=10
```

Expected:

```
HTTP 200, image/png
test.png:    PNG image data, 320 x 240, 8-bit/color RGB, non-interlaced
resized.png: PNG image data, 160 x 120, 8-bit/color RGB, non-interlaced
PASS: resized.png is 160x120
resized_wide.png: PNG image data, 640 x 100, 8-bit/color RGB, non-interlaced
width=0   -> HTTP 422
{"detail":"the uploaded file is not a valid image"}  <- HTTP 415
```

Open `resized.png` to look at the result. The response is always a PNG, whatever format was uploaded.

## 3. `POST /image/chroma` (image in, image out)

The image goes RGB → YUV with the chosen subsampling → RGB, so you see the colour detail that is lost. 4:4:4 keeps all chroma, 4:2:2 halves it horizontally, 4:2:0 halves it in both directions.

```bash
API=http://localhost:8000

# 3a. One request per subsampling mode
for m in 4:4:4 4:2:2 4:2:0; do
  curl -s -X POST $API/image/chroma -F "file=@test.png" -F "subsampling=$m" \
       -o "chroma_${m//:/}.png" -w "$m -> HTTP %{http_code}, %{content_type}\n"
done
file chroma_*.png

# 3b. Measure how much each mode degrades the image: PSNR vs the original (higher = closer)
psnr() {
  sudo docker cp "$1" practice1-api:/tmp/a.png
  sudo docker cp "$2" practice1-api:/tmp/b.png
  sudo docker exec practice1-api ffmpeg -hide_banner -i /tmp/a.png -i /tmp/b.png -lavfi psnr -f null - 2>&1 \
    | grep -o 'average:[^ ]*'
}
for m in 444 422 420; do echo "4:${m:1:1}:${m:2:1}  $(psnr test.png chroma_$m.png)"; done

# 3c. Automatic check: more chroma kept => higher PSNR
p444=$(psnr test.png chroma_444.png | cut -d: -f2)
p422=$(psnr test.png chroma_422.png | cut -d: -f2)
p420=$(psnr test.png chroma_420.png | cut -d: -f2)
awk -v a="$p444" -v b="$p422" -v c="$p420" 'BEGIN{ if (a>b && b>c) print "PASS: PSNR 4:4:4 > 4:2:2 > 4:2:0"; else print "FAIL" }'

# 3d. Unknown mode must be rejected (expect 422)
curl -s -o /dev/null -w "4:1:1 -> HTTP %{http_code}\n" -X POST $API/image/chroma -F "file=@test.png" -F "subsampling=4:1:1"
```

Expected:

```
4:4:4 -> HTTP 200, image/png
4:2:2 -> HTTP 200, image/png
4:2:0 -> HTTP 200, image/png
chroma_420.png: PNG image data, 320 x 240, 8-bit/color RGB, non-interlaced
chroma_422.png: PNG image data, 320 x 240, 8-bit/color RGB, non-interlaced
chroma_444.png: PNG image data, 320 x 240, 8-bit/color RGB, non-interlaced
4:4:4  average:52.431195
4:2:2  average:47.278824
4:2:0  average:40.396863
PASS: PSNR 4:4:4 > 4:2:2 > 4:2:0
4:1:1 -> HTTP 422
```

Compare `chroma_444.png` and `chroma_420.png` side by side: the colour edges of the pattern are visibly blurrier in 4:2:0.

## 4. `POST /jpeg/encode` (mini-JPEG: size and PSNR)

The image is converted to grayscale and run through the mini-JPEG (8×8 DCT, quantisation, zig-zag, run-length coding). `encoded_size_*` is the size of the coded data estimated by the codec's bit counter (not a real `.jpg` file) and `original_size_bytes` is the raw 8-bit grayscale size (`width*height`). `psnr_db` compares the decoded image with the grayscale original; it is `null` when they are identical.

```bash
API=http://localhost:8000

# 4a. Mini-JPEG at three qualities
for q in 10 50 90; do
  curl -s -X POST $API/jpeg/encode -F "file=@test.png" -F "quality=$q"; echo
done

# 4b. Automatic check: higher quality => bigger output and higher PSNR
get() { curl -s -X POST $API/jpeg/encode -F "file=@test.png" -F "quality=$1" | grep -o "\"$2\":[0-9.]*" | cut -d: -f2; }
s10=$(get 10 encoded_size_bytes); s90=$(get 90 encoded_size_bytes)
p10=$(get 10 psnr_db);            p90=$(get 90 psnr_db)
awk -v a="$s10" -v b="$s90" 'BEGIN{ print (a<b) ? "PASS: size q10 < q90 ("a" < "b" bytes)" : "FAIL" }'
awk -v a="$p10" -v b="$p90" 'BEGIN{ print (a<b) ? "PASS: PSNR q10 < q90 ("a" < "b" dB)" : "FAIL" }'

# 4c. Errors: quality out of range (422), not an image (415)
curl -s -o /dev/null -w "quality=101 -> HTTP %{http_code}\n" -X POST $API/jpeg/encode -F "file=@test.png" -F quality=101
curl -s -o /dev/null -w "fake.txt    -> HTTP %{http_code}\n" -X POST $API/jpeg/encode -F "file=@fake.txt"
```

Expected:

```
{"filename":"test.png","width":320,"height":240,"quality":10,"original_size_bytes":76800,"encoded_size_bits":16714,"encoded_size_bytes":2090,"compression_ratio":36.746,"psnr_db":30.33}
{"filename":"test.png","width":320,"height":240,"quality":50,"original_size_bytes":76800,"encoded_size_bits":27681,"encoded_size_bytes":3461,"compression_ratio":22.19,"psnr_db":36.47}
{"filename":"test.png","width":320,"height":240,"quality":90,"original_size_bytes":76800,"encoded_size_bits":44470,"encoded_size_bytes":5559,"compression_ratio":13.815,"psnr_db":45.9}
PASS: size q10 < q90 (2090 < 5559 bytes)
PASS: PSNR q10 < q90 (30.33 < 45.9 dB)
quality=101 -> HTTP 422
fake.txt    -> HTTP 415
```

The size and PSNR values are deterministic for a given image and quality. If you use another image, expect other numbers but the same trend: higher quality → bigger output and higher PSNR.

---

## 5. Unit tests and cleanup

```bash
cd ../..    # back to the project root

# The automated test suite (includes tests for all four endpoints)
sudo docker build --target test -t practice1-test .
sudo docker run --rm practice1-test

# Stop and remove the API container
sudo docker rm -f practice1-api
```

The generated files stay in `outputs/ex4/` (`test.png`, `resized*.png`, `chroma_*.png`).
