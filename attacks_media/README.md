# Local API attack-check fixtures

Use these files only against your own local practice_1 instance.

## Files

- `malformed_png_no_idat.png`: valid PNG signature, valid IHDR and IEND chunks,
  but deliberately has no IDAT image-data chunk.
- `tiny_1x1.png`: valid 1x1 image for checking oversized resize outputs.
- `large_5000x5000.png`: valid 25-megapixel image for checking input pixel limits.
- `sample_32x32.png`: small valid image for normal endpoint and codec-battle checks.

## 1. Corrupt PNG / missing IDAT

```bash
curl -i -F "file=@attacks_media/malformed_png_no_idat.png" \
  http://127.0.0.1:8000/jpeg/encode
```

Expected secure behavior: a controlled 4xx response, not HTTP 500.

*THIS ATTACK WAS SUCCESSFUL, REPORTED IN NoIdatAttackOutput.png (internal server error)*
FIXED IN https://github.com/gabrielnorte/VideoEncodingExercises/commit/046b7778dfda7c07af535cdb96a29a8613462193

## 2. Resize output amplification

```bash
curl -i -F "file=@attacks_media/tiny_1x1.png" -F "width=6000" -F "height=6000" \
  http://127.0.0.1:8000/image/resize -o resized.png
```

Expected secure behavior after a fix: reject output dimensions whose area exceeds
the configured output-pixel limit.

*THIS ATTACK WAS SUCCESSFUL, REPORTED IN NoLimitImageResizeAttack.png*. This allows extremely large images to be built, which is not a desired effect
FXIED IN https://github.com/gabrielnorte/VideoEncodingExercises/commit/9c943549da0f92bc3abc2f77a582668e3b22b565

## 3. API input-pixel limit

```bash
curl -i -F "file=@attacks_media/large_5000x5000.png" -F "width=1" -F "height=1" \
  http://127.0.0.1:8000/image/resize
```

*THIS ATTACK WAS UNSUCCESSFUL, it was properly blocked by the API, REPORTED IN UnsuccessfulAttack3.png*

Expected secure behavior: HTTP 413 from the API's 16-megapixel input limit.

## 4. Direct FFmpeg-service input-pixel limit

This service is mapped to localhost port 8080 in the supplied Compose file.

```bash
curl -i --data-binary @attacks_media/large_5000x5000.png \
  "http://127.0.0.1:8080/resize?width=1&height=1" -o direct-resize.png
```

Expected secure behavior after a fix: reject the 25-megapixel input with 413.
Before the fix, the service may accept it even though the API rejects it.

*THIS ATTACK WAS SUCCESFUL, REPORTED IN DirectResizeSUccesfulAttack.png*
FIXED IN https://github.com/gabrielnorte/VideoEncodingExercises/commit/f743b5dcfde1fbc3fcdcf094ccec7989d29ad127

## 5. JPEG/JPEG 2000 battle

Run one request at a time; this endpoint is CPU-intensive.

```bash
curl -i -F "file=@attacks_media/sample_32x32.png" -F "target_size_bytes=512" \
  http://127.0.0.1:8000/dwt/jpeg-battle
```

This check requires the DWT/PyWavelets dependency and the FFmpeg service.
Do not use parallel load tests while checking this endpoint.

*THIS ATTACK WAS UNSUCCEFUL, WITH A SLIGHTLY LONGER LOADING TIME THE JPEG BATTLE WAS PROPERLY CARRIED OUT WITH NO PROBLEM*

## Notes

- Start the project using its documented local Compose instructions.
- These examples assume API port 8000 and FFmpeg port 8080.
- Save response bodies to files only where `-o` is used.
- A 200 response from an intentionally vulnerable version is an observation,
  not a desired result. After applying fixes, rerun and confirm rejection.
