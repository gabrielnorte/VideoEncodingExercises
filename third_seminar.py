import json
import math
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import ffmpeg
from fastapi import APIRouter, Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from second_seminar import (
    OUTPUT_ROOT,
    _file_response,
    _save_upload,
    _video_stream,
    router as seminar2_router,
)

router = APIRouter()
OUTPUT_DIR = OUTPUT_ROOT / "sem3"

# A single-process lock: this API process runs only one ladder job at a time.
ENCODING_LADDER_LOCK = threading.Lock()
ENCODING_LADDER_TIMEOUT_SECONDS = 600
DASH_PACKAGING_TIMEOUT_SECONDS = 600
DASH_SEGMENT_DURATION_SECONDS = 4
DASH_PLAYER_SCRIPT = Path(__file__).resolve().parent / "app" / "static" / "shaka-player.compiled.js"

CODEC_ARGS = {
    "vp8": ["-c:v", "libvpx", "-crf", "30", "-b:v", "0"],
    "vp9": ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0"],
    "h265": ["-c:v", "libx265", "-preset", "medium", "-crf", "28", "-tag:v", "hvc1"],
    "av1": ["-c:v", "libsvtav1", "-preset", "8", "-crf", "35"],
}

CODEC_ENCODERS = {
    "vp8": "libvpx",
    "vp9": "libvpx-vp9",
    "h265": "libx265",
    "av1": "libsvtav1",
}


@dataclass(frozen=True)
class LadderRendition:
    name: str
    width: int
    height: int
    bitrate_kbps: int


ENCODING_LADDER = (
    LadderRendition("1080p", 1920, 1080, 5000),
    LadderRendition("720p", 1280, 720, 2500),
    LadderRendition("480p", 854, 480, 1000),
    LadderRendition("360p", 640, 360, 600),
)


class VideoEncoder:
    frame_rate = 30
    pixel_format = "yuv444p10le"

    def codec_options(self, bitrate_kbps: int) -> list[str]:
        raise NotImplementedError

    def encode(self, source: Path, output: Path, rendition: LadderRendition) -> None:
        width, height = rendition.width, rendition.height
        scale_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(source),
            "-map", "0:v:0", "-map", "0:a?",
            "-vf", scale_filter,
            *self.codec_options(rendition.bitrate_kbps),
            "-pix_fmt", self.pixel_format,
            "-r", str(self.frame_rate), "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", str(output),
        ]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=ENCODING_LADDER_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            # subprocess.run terminates and waits for the FFmpeg child on timeout.
            raise TimeoutError(
                f"Encoding {rendition.name} exceeded "
                f"{ENCODING_LADDER_TIMEOUT_SECONDS} seconds."
            ) from exc


class HEVC10BitEncoder(VideoEncoder):
    def codec_options(self, bitrate_kbps: int) -> list[str]:
        bitrate = f"{bitrate_kbps}k"
        return [
            "-c:v", "libx265",
            "-preset", "veryfast",
            "-threads", "2",
            "-x265-params", "pools=2:frame-threads=1",
            "-b:v", bitrate,
            "-maxrate", bitrate,
            "-bufsize", f"{bitrate_kbps * 2}k",
        ]


class EncodingLadderGenerator:
    def __init__(self, encoder: VideoEncoder):
        self.encoder = encoder

    def generate(
        self,
        source: Path,
        renditions: tuple[LadderRendition, ...],
        output_paths: list[Path],
    ) -> None:
        for rendition, output in zip(renditions, output_paths):
            self.encoder.encode(source, output, rendition)


def _ffmpeg_capabilities() -> dict:
    """Inspect the FFmpeg binary actually used by this API container."""
    try:
        encoder_result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            check=True, capture_output=True, text=True,
        )
        filter_result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            check=True, capture_output=True, text=True,
        )
        version_result = subprocess.run(
            ["ffmpeg", "-version"], check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HTTPException(503, detail="FFmpeg is unavailable in the API container.") from exc

    encoders = {
        line.split()[1]
        for line in encoder_result.stdout.splitlines()
        if len(line.split()) >= 2 and line.split()[0][:1] in {"V", "A", "S"}
    }
    filters = {
        parts[1]
        for line in filter_result.stdout.splitlines()
        if len(parts := line.split()) >= 3 and "->" in parts[2]
    }
    required_s2 = {
        "libx264": "libx264" in encoders,
        "aac": "aac" in encoders,
        "libmp3lame": "libmp3lame" in encoders,
        "ac3": "ac3" in encoders,
        "codecview": "codecview" in filters,
        "histogram": "histogram" in filters,
    }
    optional_s3 = {
        **{name: encoder in encoders for name, encoder in CODEC_ENCODERS.items()},
        "libvmaf": "libvmaf" in filters,
    }
    return {
        "version": version_result.stdout.splitlines()[0] if version_result.stdout else "unknown",
        "encoders": {
            name: name in encoders
            for name in sorted(
                {"libx264", "aac", "libmp3lame", "ac3", *CODEC_ENCODERS.values()}
            )
        },
        "filters": {
            name: name in filters for name in ("codecview", "histogram", "libvmaf")
        },
        "required_for_s2": required_s2,
        "optional_for_s3": optional_s3,
    }


def _require_codec_support(codec: str) -> None:
    capabilities = _ffmpeg_capabilities()
    encoder = CODEC_ENCODERS[codec]
    if not capabilities["encoders"].get(encoder, False):
        raise HTTPException(
            503, detail=f"This FFmpeg build does not provide the {encoder} encoder."
        )


@router.post("/encoding-ladder")
def encoding_ladder(file: UploadFile = File(...)):
    """Create 30 fps HEVC renditions using 10-bit 4:4:4 video for each ladder size."""
    if not ENCODING_LADDER_LOCK.acquire(blocking=False):
        file.file.close()
        raise HTTPException(
            status_code=409,
            detail="An encoding ladder job is already running. Try again later.",
        )

    input_path = None
    output_paths = [
        OUTPUT_DIR / f"encoding_ladder_{rendition.name}_{uuid.uuid4().hex}.mp4"
        for rendition in ENCODING_LADDER
    ]
    succeeded = False
    try:
        _require_codec_support("h265")
        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        generator = EncodingLadderGenerator(HEVC10BitEncoder())
        generator.generate(input_path, ENCODING_LADDER, output_paths)

        response = {
            "codec": "hevc",
            "frame_rate_fps": VideoEncoder.frame_rate,
            "pixel_format": VideoEncoder.pixel_format,
            "bit_depth": 10,
            "chroma_subsampling": "4:4:4",
            "renditions": [
                {
                    "name": rendition.name,
                    "width": rendition.width,
                    "height": rendition.height,
                    "bitrate_kbps": rendition.bitrate_kbps,
                    "frame_rate_fps": VideoEncoder.frame_rate,
                    "filename": output.name,
                    "download_url": f"/encoding-ladder/{output.name}",
                }
                for rendition, output in zip(ENCODING_LADDER, output_paths)
            ],
        }
        succeeded = True
        return response

    except HTTPException:
        raise
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except (ffmpeg.Error, subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None)
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        raise HTTPException(
            status_code=422,
            detail=(detail or "FFmpeg could not generate the encoding ladder.")[-3000:],
        ) from exc
    finally:
        if not succeeded:
            for output in output_paths:
                output.unlink(missing_ok=True)
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()
        ENCODING_LADDER_LOCK.release()


@router.get("/encoding-ladder/dash-player.js")
def dash_player_script():
    if not DASH_PLAYER_SCRIPT.is_file():
        raise HTTPException(500, detail="The DASH player library is missing.")
    return FileResponse(DASH_PLAYER_SCRIPT, media_type="application/javascript")


@router.get("/encoding-ladder/{filename}")
def download_ladder_rendition(filename: str):
    """Download a rendition produced by the encoding-ladder endpoint."""
    if Path(filename).name != filename or not filename.endswith(".mp4"):
        raise HTTPException(status_code=404, detail="Encoding ladder rendition not found.")
    path = (OUTPUT_DIR / filename).resolve()
    if path.parent != OUTPUT_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Encoding ladder rendition not found.")
    return FileResponse(path, media_type="video/mp4", filename=filename)


def _dash_player_html(package_id: str) -> str:
    manifest_url = f"/encoding-ladder/dash/{package_id}/manifest.mpd"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>DASH encoding ladder player</title>
  <script src="/encoding-ladder/dash-player.js"></script>
  <style>
    body {{ font: 16px system-ui, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; }}
    video {{ width: 100%; background: #111; }}
    button, select {{ font: inherit; margin: .4rem .3rem .4rem 0; padding: .45rem; }}
    #events {{ height: 10rem; overflow: auto; white-space: pre-wrap; background: #f3f3f3; padding: .7rem; }}
    #status {{ min-height: 1.5em; }}
  </style>
</head>
<body>
  <h1>DASH encoding ladder</h1>
  <video id="video" controls playsinline></video>
  <p>
    <label for="quality">Quality:</label>
    <select id="quality"><option value="auto">Auto (adaptive)</option></select>
    <button id="record">Start recording</button>
    <button id="download-log">Download quality log</button>
    <a id="recording-download" hidden>Download recording</a>
  </p>
  <p id="status" role="status">Loading player…</p>
  <h2>Quality changes</h2>
  <pre id="events" aria-live="polite"></pre>
  <script>
    (async () => {{
      const video = document.getElementById('video');
      const quality = document.getElementById('quality');
      const status = document.getElementById('status');
      const eventList = document.getElementById('events');
      const recordButton = document.getElementById('record');
      const logButton = document.getElementById('download-log');
      const recordingDownload = document.getElementById('recording-download');
      if (!window.shaka) {{
        status.textContent = 'Shaka Player could not load. Check the connection and reload this page.';
        return;
      }}
      const player = new shaka.Player();
      const changes = [];
      let lastTrack = '';
      let recorder;
      let recordingChunks = [];

      function currentTrack() {{
        return player.getVariantTracks().find(track => track.active);
      }}

      function noteQualityChange(eventName) {{
        const track = currentTrack();
        if (!track) return;
        const key = `${{track.id}}:${{track.bandwidth}}:${{track.width}}x${{track.height}}`;
        if (key === lastTrack) return;
        lastTrack = key;
        const change = {{
          elapsed_seconds: Number(video.currentTime.toFixed(3)),
          timestamp: new Date().toISOString(),
          resolution: `${{track.width}}x${{track.height}}`,
          bandwidth_bps: track.bandwidth,
          trigger: eventName
        }};
        changes.push(change);
        eventList.textContent += `${{change.elapsed_seconds.toFixed(3)}}s — ${{change.resolution}}, ${{change.bandwidth_bps}} bit/s (${{eventName}})\\n`;
        eventList.scrollTop = eventList.scrollHeight;
        logButton.disabled = false;
      }}

      function updateQualityOptions() {{
        const selected = quality.value;
        quality.replaceChildren(new Option('Auto (adaptive)', 'auto'));
        for (const track of player.getVariantTracks()) {{
          quality.add(new Option(`${{track.height}}p · ${{Math.round(track.bandwidth / 1000)}} kb/s`, String(track.id)));
        }}
        quality.value = [...quality.options].some(option => option.value === selected) ? selected : 'auto';
      }}

      function download(data, type, filename) {{
        const link = document.createElement('a');
        link.href = URL.createObjectURL(new Blob([data], {{type}}));
        link.download = filename;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      }}

      quality.addEventListener('change', () => {{
        if (quality.value === 'auto') {{
          player.configure({{abr: {{enabled: true}}}});
          return;
        }}
        const track = player.getVariantTracks().find(item => String(item.id) === quality.value);
        if (track) {{
          player.configure({{abr: {{enabled: false}}}});
          player.selectVariantTrack(track, true);
        }}
      }});
      player.addEventListener('trackschanged', updateQualityOptions);
      player.addEventListener('variantchanged', () => noteQualityChange('adaptation'));
      player.addEventListener('adaptation', () => noteQualityChange('adaptation'));

      logButton.disabled = true;
      logButton.addEventListener('click', () => {{
        download(JSON.stringify({{manifest: '{manifest_url}', changes}}, null, 2),
          'application/json', 'quality-changes.json');
      }});
      recordButton.addEventListener('click', () => {{
        if (recorder && recorder.state === 'recording') {{
          recorder.stop();
          recordButton.disabled = true;
          recordButton.textContent = 'Saving recording…';
          return;
        }}
        const capture = video.captureStream || video.mozCaptureStream;
        if (!capture || !window.MediaRecorder) {{
          status.textContent = 'This browser does not support playback recording.';
          return;
        }}
        const stream = capture.call(video);
        const mimeType = ['video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm']
          .find(type => MediaRecorder.isTypeSupported(type));
        recorder = mimeType ? new MediaRecorder(stream, {{mimeType}}) : new MediaRecorder(stream);
        recordingChunks = [];
        recorder.ondataavailable = event => {{ if (event.data.size) recordingChunks.push(event.data); }};
        recorder.onstop = () => {{
          const blob = new Blob(recordingChunks, {{type: recorder.mimeType || 'video/webm'}});
          recordingDownload.href = URL.createObjectURL(blob);
          recordingDownload.download = 'dash-playback.webm';
          recordingDownload.hidden = false;
          recordButton.disabled = false;
          recordButton.textContent = 'Start recording';
          status.textContent = 'Recording ready to download. Download the quality log to match changes by playback time.';
        }};
        recorder.start(1000);
        recordButton.textContent = 'Stop and save recording';
        status.textContent = 'Recording playback. Quality changes are logged with playback timestamps.';
      }});

      try {{
        await player.attach(video);
        await player.load('{manifest_url}');
        player.configure({{abr: {{enabled: true}}}});
        updateQualityOptions();
        noteQualityChange('initial');
        status.textContent = 'Ready. Auto adapts to available bandwidth; choose a resolution to lock quality.';
      }} catch (error) {{
        status.textContent = `Player error: ${{error.message}}`;
        console.error(error);
      }}
    }})();
  </script>
</body>
</html>"""


@router.post("/encoding-ladder/dash")
def package_encoding_ladder_as_dash(ladder: dict = Body(...)):
    """Package the JSON descriptor returned by /encoding-ladder as browser-friendly DASH."""
    renditions = ladder.get("renditions")
    if not isinstance(renditions, list) or len(renditions) != len(ENCODING_LADDER):
        raise HTTPException(422, detail="Expected the four renditions from an encoding-ladder response.")
    if any(not isinstance(item, dict) or not isinstance(item.get("name"), str) for item in renditions):
        raise HTTPException(422, detail="Each encoding-ladder rendition must have a name.")

    by_name = {item["name"]: item for item in renditions}
    if len(by_name) != len(ENCODING_LADDER):
        raise HTTPException(422, detail="Each encoding-ladder rendition must have a unique name.")

    input_paths = []
    for rendition in ENCODING_LADDER:
        item = by_name.get(rendition.name)
        if not item or any(
            item.get(key) != expected
            for key, expected in (
                ("width", rendition.width),
                ("height", rendition.height),
                ("bitrate_kbps", rendition.bitrate_kbps),
            )
        ):
            raise HTTPException(422, detail=f"Invalid {rendition.name} rendition metadata.")
        filename = item.get("filename")
        prefix = f"encoding_ladder_{rendition.name}_"
        if (
            not isinstance(filename, str)
            or not filename.startswith(prefix)
            or not filename.endswith(".mp4")
            or len(filename) != len(prefix) + 32 + 4
            or any(char not in "0123456789abcdef" for char in filename[len(prefix):-4])
        ):
            raise HTTPException(422, detail=f"Invalid filename for {rendition.name} rendition.")
        path = (OUTPUT_DIR / filename).resolve()
        if path.parent != OUTPUT_DIR.resolve() or not path.is_file():
            raise HTTPException(404, detail=f"The {rendition.name} rendition file was not found.")
        input_paths.append(path)

    package_id = uuid.uuid4().hex
    package_dir = OUTPUT_DIR / "dash" / package_id
    manifest_path = package_dir / "manifest.mpd"

    command = ["ffmpeg", "-hide_banner", "-y"]
    for path in input_paths:
        command += ["-i", str(path)]
    for input_index in range(len(input_paths)):
        command += ["-map", f"{input_index}:v:0"]
    try:
        first_probe = ffmpeg.probe(str(input_paths[0]))
        has_audio = any(stream.get("codec_type") == "audio" for stream in first_probe.get("streams", []))
        if has_audio:
            command += ["-map", "0:a:0"]

        command += [
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-threads", "2",
            "-pix_fmt", "yuv420p",
            "-g", str(VideoEncoder.frame_rate * DASH_SEGMENT_DURATION_SECONDS),
            "-keyint_min", str(VideoEncoder.frame_rate * DASH_SEGMENT_DURATION_SECONDS),
            "-sc_threshold", "0",
        ]
        for index, rendition in enumerate(ENCODING_LADDER):
            bitrate = f"{rendition.bitrate_kbps}k"
            command += [
                f"-b:v:{index}", bitrate,
                f"-maxrate:v:{index}", bitrate,
                f"-bufsize:v:{index}", f"{rendition.bitrate_kbps * 2}k",
            ]
        if has_audio:
            command += ["-c:a", "aac", "-b:a", "128k"]

        adaptation_sets = "id=0,streams=v"
        if has_audio:
            adaptation_sets += " id=1,streams=a"
        command += [
            "-f", "dash",
            "-seg_duration", str(DASH_SEGMENT_DURATION_SECONDS),
            "-use_template", "1",
            "-use_timeline", "1",
            "-init_seg_name", "init-$RepresentationID$.m4s",
            "-media_seg_name", "chunk-$RepresentationID$-$Number%05d$.m4s",
            "-adaptation_sets", adaptation_sets,
            str(manifest_path),
        ]
        package_dir.mkdir(parents=True, exist_ok=False)
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=DASH_PACKAGING_TIMEOUT_SECONDS,
        )
        if not manifest_path.is_file():
            raise RuntimeError("FFmpeg completed without creating the DASH manifest.")
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(package_dir, ignore_errors=True)
        raise HTTPException(504, detail="DASH packaging exceeded its time limit.") from exc
    except (ffmpeg.Error, subprocess.CalledProcessError, OSError, RuntimeError) as exc:
        shutil.rmtree(package_dir, ignore_errors=True)
        detail = getattr(exc, "stderr", None)
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        raise HTTPException(
            422, detail=(detail or "FFmpeg could not package the DASH ladder.")[-3000:]
        ) from exc

    return {
        "manifest_url": f"/encoding-ladder/dash/{package_id}/manifest.mpd",
        "player_url": f"/encoding-ladder/dash/{package_id}/player",
        "rendition_count": len(ENCODING_LADDER),
        "video_codec": "h264",
        "segment_duration_seconds": DASH_SEGMENT_DURATION_SECONDS,
    }


@router.get("/encoding-ladder/dash/{package_id}/player", response_class=HTMLResponse)
def play_dash_ladder(package_id: str):
    if len(package_id) != 32 or any(char not in "0123456789abcdef" for char in package_id):
        raise HTTPException(404, detail="DASH package not found.")
    package_dir = (OUTPUT_DIR / "dash" / package_id).resolve()
    if package_dir.parent != (OUTPUT_DIR / "dash").resolve() or not (package_dir / "manifest.mpd").is_file():
        raise HTTPException(404, detail="DASH package not found.")
    return HTMLResponse(_dash_player_html(package_id))


@router.get("/encoding-ladder/dash/{package_id}/{asset_name}")
def get_dash_asset(package_id: str, asset_name: str):
    if (
        len(package_id) != 32
        or any(char not in "0123456789abcdef" for char in package_id)
        or Path(asset_name).name != asset_name
    ):
        raise HTTPException(404, detail="DASH asset not found.")
    package_dir = (OUTPUT_DIR / "dash" / package_id).resolve()
    asset_path = (package_dir / asset_name).resolve()
    if (
        package_dir.parent != (OUTPUT_DIR / "dash").resolve()
        or asset_path.parent != package_dir
        or not asset_path.is_file()
    ):
        raise HTTPException(404, detail="DASH asset not found.")
    media_type = "application/dash+xml" if asset_name.endswith(".mpd") else "video/iso.segment"
    return FileResponse(asset_path, media_type=media_type)


@router.get("/video-capabilities")
def video_capabilities():
    """Report encoder and filter support in the running API container."""
    return _ffmpeg_capabilities()


@router.post("/convert-codec")
def convert_codec(
    file: UploadFile = File(...),
    codec: Literal["vp8", "vp9", "h265", "av1"] = Form(...),
):
    input_path = None
    output_path = None
    try:
        _require_codec_support(codec)
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        container = "matroska" if codec == "vp8" else "mp4"
        extension = "mkv" if codec == "vp8" else "mp4"
        output_path = OUTPUT_DIR / f"converted_{codec}_{uuid.uuid4().hex}.{extension}"

        command = [
            "ffmpeg", "-hide_banner", "-y",
            "-i", str(input_path),
            "-map", "0:v:0",
            "-map", "0:a?",
            *CODEC_ARGS[codec],
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
        ]
        if container == "matroska":
            command += ["-f", "matroska"]
        else:
            command += ["-movflags", "+faststart"]
        command.append(str(output_path))

        subprocess.run(command, check=True, capture_output=True, text=True)

        if codec == "vp8":
            return FileResponse(
                output_path,
                media_type="video/x-matroska",
                filename="converted_vp8.mkv",
            )
        return _file_response(output_path, f"converted_{codec}.mp4")

    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError, OSError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail="FFmpeg could not process this video with the selected codec.",
        ) from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@router.post("/compare-codecs")
def compare_codecs(
    file: UploadFile = File(...),
    duration_seconds: int = Form(20),
):
    if duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")

    input_path = None
    results = []
    generated_paths = []
    try:
        capabilities = _ffmpeg_capabilities()
        missing_encoders = [
            CODEC_ENCODERS[codec]
            for codec in CODEC_ARGS
            if not capabilities["encoders"].get(CODEC_ENCODERS[codec], False)
        ]
        if missing_encoders:
            raise HTTPException(
                503, detail="Missing FFmpeg encoders: " + ", ".join(missing_encoders)
            )
        use_vmaf = capabilities["filters"].get("libvmaf", False)
        quality_metric = "vmaf" if use_vmaf else "psnr"

        input_path = _save_upload(file)
        _video_stream(ffmpeg.probe(str(input_path)))
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        for codec, video_args in CODEC_ARGS.items():
            container = "matroska" if codec == "vp8" else "mp4"
            extension = "mkv" if codec == "vp8" else "mp4"
            output_path = OUTPUT_DIR / f"comparison_{codec}_{uuid.uuid4().hex}.{extension}"
            vmaf_log = OUTPUT_DIR / f"{output_path.stem}_vmaf.json"
            generated_paths.extend((output_path, vmaf_log))

            command = [
                "ffmpeg", "-hide_banner", "-y",
                "-i", str(input_path),
                "-t", str(duration_seconds),
                "-map", "0:v:0",
                "-map", "0:a?",
                *video_args,
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "128k",
            ]
            if container == "matroska":
                command += ["-f", "matroska"]
            else:
                command += ["-movflags", "+faststart"]
            command.append(str(output_path))

            start = time.perf_counter()
            subprocess.run(command, check=True, capture_output=True, text=True)
            encode_seconds = time.perf_counter() - start

            # libvmaf expects distorted first and reference second.
            comparison_filter = (
                "[0:v]setpts=PTS-STARTPTS[reference];"
                "[1:v]setpts=PTS-STARTPTS[distorted];"
            )
            if use_vmaf:
                comparison_filter += (
                    "[distorted][reference]"
                    "libvmaf=model=path=/usr/local/share/libvmaf/vmaf_v0.6.1.json:"
                    f"log_fmt=json:log_path={vmaf_log}:n_threads=4"
                )
                subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-y",
                        "-i", str(input_path), "-i", str(output_path),
                        "-filter_complex", comparison_filter,
                        "-an", "-f", "null", "-",
                    ],
                    check=True, capture_output=True, text=True,
                )
                with vmaf_log.open() as log_file:
                    quality_score = json.load(log_file)["pooled_metrics"]["vmaf"]["mean"]
            else:
                comparison_filter += "[distorted][reference]psnr=stats_file=-"
                measurement = subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-y",
                        "-i", str(input_path), "-i", str(output_path),
                        "-filter_complex", comparison_filter,
                        "-an", "-f", "null", "-",
                    ],
                    check=True, capture_output=True, text=True,
                )
                match = re.search(
                    r"\baverage:(inf|[-+]?(?:\d+(?:\.\d*)?|\.\d+))",
                    measurement.stderr,
                )
                if match is None:
                    raise HTTPException(
                        422, detail="FFmpeg completed without returning a PSNR summary."
                    )
                quality_score = float(match.group(1))
                if not math.isfinite(quality_score):
                    quality_score = None

            result = {
                "codec": codec,
                "container": container,
                "output_file": output_path.name,
                "file_size_bytes": output_path.stat().st_size,
                "encoding_time_seconds": round(encode_seconds, 3),
                "quality_metric": quality_metric,
                "quality_score": quality_score,
            }
            result["vmaf_mean" if use_vmaf else "psnr_mean_db"] = quality_score
            results.append(result)
            vmaf_log.unlink(missing_ok=True)

        return {
            "duration_seconds": duration_seconds,
            "quality_metric": quality_metric,
            "outputs_directory": str(OUTPUT_DIR),
            "results": results,
        }

    except HTTPException:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        raise
    except subprocess.CalledProcessError as exc:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        detail = (exc.stderr or str(exc))[-3000:]
        raise HTTPException(422, detail=detail) from exc
    except ffmpeg.Error as exc:
        for generated_path in generated_paths:
            generated_path.unlink(missing_ok=True)
        detail = exc.stderr.decode(errors="replace") if exc.stderr else str(exc)
        raise HTTPException(422, detail=detail[-3000:]) from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


# `uvicorn third_seminar:app` serves seminar 2 + seminar 3 endpoints together.
app = FastAPI()
app.include_router(seminar2_router)
app.include_router(router)