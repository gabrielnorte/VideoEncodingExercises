# 1. Start the two-container stack (FFmpeg on 8080, API on 8000)
sudo docker compose down --remove-orphans
sudo docker compose up -d --build ffmpeg api
sudo docker compose ps

until curl -fsS http://localhost:8080/health >/dev/null; do sleep 2; done
until curl -fsS http://localhost:8000/health >/dev/null; do sleep 2; done

# 2. Verify health & container communication on ports 8080 and 8000
echo "FFmpeg service (:8080):"
curl -sS http://localhost:8080/health; echo
echo "API service (:8000):"
curl -sS http://localhost:8000/health; echo
echo "API -> FFmpeg bridge (/ffmpeg/version):"
curl -sS http://localhost:8000/ffmpeg/version; echo

# 3. End-to-end terminal smoke tests against port 8000 (API -> FFmpeg :8080)
mkdir -p outputs/ex7

# 3a. RGB -> YUV
curl -fsS -X POST http://localhost:8000/color/rgb-to-yuv \
  -H "Content-Type: application/json" \
  -d '{"r":255,"g":0,"b":0}' && echo

# 3b. Image Resize (API :8000 -> FFmpeg :8080)
curl -fsS -D outputs/ex7/resize_headers.txt -o outputs/ex7/resized.png \
  -X POST http://localhost:8000/image/resize \
  -F "file=@media/square.png" -F "width=160" -F "height=120"
grep -iE "^HTTP|^content-type|^x-ffmpeg-backend" outputs/ex7/resize_headers.txt | tr -d '\r'
file outputs/ex7/resized.png

# 3c. Chroma Subsampling (4:4:4, 4:2:2, 4:2:0)
for mode in 4:4:4 4:2:2 4:2:0; do
  curl -fsS -o "outputs/ex7/chroma_${mode//:/}.png" \
    -X POST http://localhost:8000/image/chroma \
    -F "file=@media/square.png" -F "subsampling=$mode"
  file "outputs/ex7/chroma_${mode//:/}.png"
done

# 3d. Mini-JPEG Encode
curl -fsS -X POST http://localhost:8000/jpeg/encode \
  -F "file=@media/square.png" -F "quality=50" && echo

# 3e. DWT & JPEG vs JPEG 2000 Battle
curl -fsS -X POST http://localhost:8000/dwt/jpeg-battle \
  -F "file=@media/square.png" -F "target_size_bytes=10000" -F "wavelet=db2" \
  -o outputs/ex7/battle.json
head -c 300 outputs/ex7/battle.json; echo

# 4. Run full pytest suite + coverage report (>= 70%) inside Docker
sudo docker compose run --rm --build test

# 5. Inspect logs and tear down containers
sudo docker compose logs --tail=50 api
sudo docker compose logs --tail=50 ffmpeg
sudo docker compose down