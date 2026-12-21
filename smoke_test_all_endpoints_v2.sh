#!/usr/bin/env bash
set -Eeuo pipefail

API_URL="${API_URL:-http://localhost:8000}"
FFMPEG_URL="${FFMPEG_URL:-http://localhost:8080}"
API_SERVICE="${API_SERVICE:-api}"

for tool in docker curl jq; do
    command -v "$tool" >/dev/null || {
        echo "ERROR: Missing dependency: $tool"
        exit 1
    }
done

docker compose version >/dev/null

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

VIDEO="$TMP_DIR/smoke-video.mp4"
NO_AUDIO_VIDEO="$TMP_DIR/smoke-video-noaudio.mp4"
BODY="$TMP_DIR/body"
OPENAPI="$TMP_DIR/openapi.json"

PASS_COUNT=0
SKIP_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    echo "PASS  $1"
}

skip() {
    SKIP_COUNT=$((SKIP_COUNT + 1))
    echo "SKIP  $1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    echo "FAIL  $1"
}

request_status() {
    curl -sS --connect-timeout 8 --max-time 300 \
        -o "$BODY" -w '%{http_code}' "$@"
}

expect_status() {
    local expected="$1"
    local label="$2"
    shift 2

    local actual
    actual="$(request_status "$@")"

    if [[ "$actual" == "$expected" ]]; then
        pass "$label (HTTP $actual)"
    else
        fail "$label (expected $expected, got $actual)"
        cat "$BODY" 2>/dev/null || true
    fi
}

echo
echo "== PREFLIGHT =="

docker compose ps

expect_status 200 "FFmpeg health" "$FFMPEG_URL/health"
expect_status 200 "FFmpeg version" "$FFMPEG_URL/version"
expect_status 200 "API health" "$API_URL/health"

echo
echo "== GENERATE TEST VIDEOS =="

# Generate files inside the API container and stream them to the host.
docker compose exec -T "$API_SERVICE" sh -lc '
ffmpeg -hide_banner -loglevel error -y \
-f lavfi -i "testsrc2=size=160x90:rate=12" \
-f lavfi -i "sine=frequency=880:sample_rate=44100" \
-t 20 -c:v libx264 -preset ultrafast \
-pix_fmt yuv420p -c:a aac -b:a 64k \
-shortest /tmp/smoke-test.mp4 &&
cat /tmp/smoke-test.mp4
' > "$VIDEO"

docker compose exec -T "$API_SERVICE" sh -lc '
ffmpeg -hide_banner -loglevel error -y \
-f lavfi -i "testsrc2=size=160x90:rate=12" \
-t 3 -c:v libx264 -preset ultrafast \
-pix_fmt yuv420p /tmp/smoke-noaudio.mp4 &&
cat /tmp/smoke-noaudio.mp4
' > "$NO_AUDIO_VIDEO"

if [[ -s "$VIDEO" && -s "$NO_AUDIO_VIDEO" ]]; then
    pass "Synthetic video fixtures generated"
else
    echo "ERROR: Video generation failed"
    exit 1
fi

echo
echo "== OPENAPI ROUTES =="

request_status "$API_URL/openapi.json" >/dev/null

cp "$BODY" "$OPENAPI"

if jq -e '.paths | type == "object"' "$OPENAPI" >/dev/null; then
    pass "OpenAPI document is valid JSON"
else
    fail "OpenAPI document"
fi

for route in \
    /health \
    /video-info \
    /resolution \
    /chroma-subsample \
    /package-bbb \
    /track-counter \
    /macroblocks-motion-vectors \
    /yuv-histogram \
    /encode-bbb \
    /video-capabilities \
    /convert-codec \
    /compare-codecs \
    /color/rgb-to-yuv \
    /image/resize \
    /image/chroma \
    /jpeg/encode \
    /dwt/jpeg-battle
do
    if jq -e --arg r "$route" '.paths | has($r)' "$OPENAPI" >/dev/null; then
        pass "Route registered: $route"
    else
        fail "Missing route: $route"
    fi
done

echo
echo "== API DOCUMENTATION =="

expect_status 200 "Swagger UI" "$API_URL/docs"

echo
echo "== S2 VIDEO ENDPOINTS =="

expect_status 200 "Video info" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    "$API_URL/video-info"

expect_status 200 "Resolution conversion" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    -F "width=128" -F "height=72" \
    "$API_URL/resolution"

expect_status 200 "Chroma subsampling" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    -F "subsampling=420" \
    "$API_URL/chroma-subsample"

expect_status 200 "BBB package" \
    -X POST "$API_URL/package-bbb"

expect_status 200 "Track counter" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    "$API_URL/track-counter"

expect_status 200 "Macroblocks and motion vectors" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    "$API_URL/macroblocks-motion-vectors"

expect_status 200 "YUV histogram" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    "$API_URL/yuv-histogram"

echo
echo "== S3 CAPABILITIES =="

request_status "$API_URL/video-capabilities" >/dev/null

if [[ "$?" == 0 ]]; then
    pass "Video capabilities endpoint reachable"
fi

echo
echo "== S3 CODEC ENDPOINTS =="

expect_status 200 "Codec conversion" \
    -X POST -F "file=@$VIDEO;type=video/mp4" \
    -F "codec=vp8" \
    "$API_URL/convert-codec"

echo
echo "== ORIGINAL P1 ENDPOINTS =="

expect_status 200 "RGB to YUV" \
    -X POST -H "Content-Type: application/json" \
    -d '{"r":255,"g":0,"b":0}' \
    "$API_URL/color/rgb-to-yuv"

echo
echo "== SUMMARY =="

echo "Passed: $PASS_COUNT"
echo "Skipped: $SKIP_COUNT"
echo "Failed: $FAIL_COUNT"

if [[ "$FAIL_COUNT" -gt 0 ]]; then
    exit 1
fi

echo "Smoke tests completed."
