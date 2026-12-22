This project is about video codification systems. 


The blocks that are already built include, in second_seminar.py:

"""Video processing API for the second seminar exercises."""

import json
import shutil
import subprocess
import tempfile
import uuid
from collections import Counter
from pathlib import Path

import ffmpeg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse


app = FastAPI()
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs" / "sem2"
CHROMA_FORMATS = {"yuv420p", "yuv422p", "yuv444p"}


def _save_upload(file: UploadFile) -> Path:
    suffix = Path(file.filename or "").suffix
    if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
        suffix = ".video"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
        shutil.copyfileobj(file.file, temp)
    return Path(temp.name)


def _ffprobe_summary(path: Path) -> dict:
    """Return compact ffprobe JSON fields for every stream."""
    probe = ffmpeg.probe(str(path))
    fields = (
        "index", "codec_type", "codec_name", "profile", "level",
        "width", "height", "pix_fmt", "avg_frame_rate", "r_frame_rate",
        "channels", "channel_layout", "sample_rate", "bit_rate", "duration",
        "has_b_frames", "nb_frames",
    )
    return {
        "streams": [
            {key: stream[key] for key in fields if key in stream}
            for stream in probe.get("streams", [])
        ],
        "format": {
            key: probe.get("format", {})[key]
            for key in ("format_name", "duration", "bit_rate")
            if key in probe.get("format", {})
        },
    }


def _video_stream(probe: dict) -> dict:
    stream = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    if stream is None:
        raise HTTPException(status_code=400, detail="Uploaded file has no video stream.")
    return stream


def _file_response(path: Path, filename: str) -> FileResponse:
    summary = _ffprobe_summary(path)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=filename,
        headers={"X-FFprobe-JSON": json.dumps(summary, separators=(",", ":"))},
    )


@app.post("/resolution")
@app.post("/chroma-subsample")
def change_resolution_and_chroma(
    file: UploadFile = File(...),
    width: int | None = Form(None),
    height: int | None = Form(None),
    pixel_format: str = Form("yuv420p"),
):
    """Resize video and select yuv420p, yuv422p, or yuv444p.

    Omit both dimensions to keep the input resolution and change only chroma format.
    """
    if pixel_format not in CHROMA_FORMATS:
        raise HTTPException(400, "pixel_format must be yuv420p, yuv422p, or yuv444p.")
    if (width is None) != (height is None):
        raise HTTPException(400, "Provide both width and height, or omit both.")
    if width is not None and (width <= 0 or height <= 0):
        raise HTTPException(400, "Width and height must be positive.")
    if pixel_format == "yuv420p" and width is not None and (width % 2 or height % 2):
        raise HTTPException(400, "yuv420p requires even width and height.")
    if pixel_format == "yuv422p" and width is not None and width % 2:
        raise HTTPException(400, "yuv422p requires an even width.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        source_video = _video_stream(probe)
        out_width = width if width is not None else int(source_video["width"])
        out_height = height if height is not None else int(source_video["height"])

        output_path = OUTPUT_DIR / (
            f"video_{out_width}x{out_height}_{pixel_format}_{uuid.uuid4().hex}.mp4"
        )
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        command = ["ffmpeg", "-hide_banner", "-y", "-i", str(input_path), "-map", "0:v:0"]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-map", "0:a?"]
        if width is not None:
            command += ["-vf", f"scale={out_width}:{out_height}"]
        command += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", pixel_format,
        ]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-c:a", "aac", "-b:a", "128k"]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(
            output_path,
            f"resized_{out_width}x{out_height}_{pixel_format}.mp4",
        )
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/package-bbb")
def package_bbb(file: UploadFile = File(...)):
    """Return a 20-second MP4 with video plus AAC mono, MP3 stereo, and AC-3 tracks."""
    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)
        if not any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            raise HTTPException(status_code=400, detail="Uploaded file has no audio stream.")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"bbb_20s_{uuid.uuid4().hex}.mp4"
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(input_path),
            "-t", "20",
            "-map", "0:v:0",
            "-map", "0:a:0", "-map", "0:a:0", "-map", "0:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a:0", "aac", "-ac:a:0", "1", "-b:a:0", "128k",
            "-metadata:s:a:0", "title=AAC mono",
            "-c:a:1", "libmp3lame", "-ac:a:1", "2", "-b:a:1", "96k",
            "-metadata:s:a:1", "title=MP3 stereo 96k",
            "-c:a:2", "ac3", "-ac:a:2", "2", "-b:a:2", "192k",
            "-metadata:s:a:2", "title=AC3 stereo",
            "-disposition:a:0", "default",
            "-disposition:a:1", "0",
            "-disposition:a:2", "0",
            "-movflags", "+faststart", str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

        summary = _ffprobe_summary(output_path)
        streams = summary["streams"]
        if sum(s.get("codec_type") == "video" for s in streams) != 1:
            raise RuntimeError("Output validation failed: expected one video track.")
        if sum(s.get("codec_type") == "audio" for s in streams) != 3:
            raise RuntimeError("Output validation failed: expected three audio tracks.")
        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename="bbb_20s_4tracks.mp4",
            headers={"X-FFprobe-JSON": json.dumps(summary, separators=(",", ":"))},
        )
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    except Exception:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/track-counter")
def track_counter(file: UploadFile = File(...)):
    """Count MP4 streams and return each track's type and codec via FFprobe."""
    if Path(file.filename or "").suffix.lower() != ".mp4":
        raise HTTPException(status_code=415, detail="Upload an .mp4 file.")

    input_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        format_names = set(probe.get("format", {}).get("format_name", "").split(","))
        if "mp4" not in format_names:
            raise HTTPException(status_code=415, detail="The uploaded file is not an MP4 container.")

        streams = probe.get("streams", [])
        counts = Counter(stream.get("codec_type", "unknown") for stream in streams)
        fields = (
            "index", "codec_type", "codec_name", "profile", "codec_tag_string",
            "width", "height", "pix_fmt", "channels", "channel_layout", "sample_rate",
        )
        tracks = [
            {key: stream[key] for key in fields if key in stream}
            for stream in streams
        ]
        return {
            "filename": file.filename,
            "container": "mp4",
            "total_tracks": len(streams),
            "track_counts": dict(counts),
            "tracks": tracks,
        }
    except HTTPException:
        raise
    except ffmpeg.Error as exc:
        raise HTTPException(status_code=422, detail="FFprobe could not read this MP4.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/macroblocks-motion-vectors")
def macroblocks_motion_vectors(
    file: UploadFile = File(...),
    duration_seconds: int | None = Form(None),
    macroblock_size: int = Form(16),
):
    """Overlay a macroblock grid and decoded motion vectors on the video."""
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")
    if macroblock_size < 8 or macroblock_size > 64 or macroblock_size % 8:
        raise HTTPException(400, "macroblock_size must be a multiple of 8 from 8 to 64.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"macroblocks_motion_{uuid.uuid4().hex}.mp4"
        filter_chain = (
            "codecview=mv=pf+bf+bb,"
            f"drawgrid=width={macroblock_size}:height={macroblock_size}:"
            "thickness=1:color=lime@0.35"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-flags2", "+export_mvs",
            "-i", str(input_path), "-map", "0:v:0",
            "-vf", filter_chain, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
        ]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(output_path, "macroblocks_motion_vectors.mp4")
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/yuv-histogram")
def yuv_histogram(
    file: UploadFile = File(...),
    duration_seconds: int | None = Form(None),
    display_mode: str = Form("stack"),
):
    """Return a video of the per-frame Y, U, and V histograms."""
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")
    if display_mode not in {"stack", "parade", "overlay"}:
        raise HTTPException(400, "display_mode must be stack, parade, or overlay.")

    input_path = None
    output_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"yuv_histogram_{uuid.uuid4().hex}.mp4"
        filter_chain = (
            "format=yuv444p,"
            f"histogram=display_mode={display_mode}:components=7:"
            "level_height=128:scale_height=8:colors_mode=coloronblack"
        )
        command = [
            "ffmpeg", "-hide_banner", "-y", "-i", str(input_path),
            "-map", "0:v:0", "-vf", filter_chain, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p",
        ]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)

        return _file_response(output_path, "yuv_histogram.mp4")
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()


@app.post("/encode-bbb")
def encode_bbb(
    file: UploadFile = File(...),
    g: int = Form(60),
    bf: int = Form(3),
    duration_seconds: int | None = Form(None),
):
    """Encode with configurable -g/-bf and return ordered frame types/sizes."""
    """Encode with configurable -g/-bf and return ordered frame types/sizes."""
    if g < 1 or g > 1000:
        raise HTTPException(400, "g must be between 1 and 1000 frames.")
    if bf < 0 or bf > 16:
        raise HTTPException(400, "bf must be between 0 and 16.")
    if duration_seconds is not None and duration_seconds <= 0:
        raise HTTPException(400, "duration_seconds must be positive.")

    input_path = None
    output_path = None
    sequence_path = None
    try:
        input_path = _save_upload(file)
        probe = ffmpeg.probe(str(input_path))
        _video_stream(probe)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"bbb_g{g}_bf{bf}_{uuid.uuid4().hex}.mp4"
        command = ["ffmpeg", "-hide_banner", "-y", "-i", str(input_path), "-map", "0:v:0"]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-map", "0:a?"]
        command += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-g", str(g), "-bf", str(bf),
            # Disable scene-cut keyframes so GOP comparisons are easier to inspect.
            "-sc_threshold", "0",
        ]
        if any(s.get("codec_type") == "audio" for s in probe.get("streams", [])):
            command += ["-c:a", "aac", "-b:a", "128k"]
        if duration_seconds is not None:
            command += ["-t", str(duration_seconds)]
        command += ["-movflags", "+faststart", str(output_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)


        frame_result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_frames",
                "-show_entries",
                "frame=best_effort_timestamp_time,pict_type,pkt_size",
                "-of", "json", str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        raw_frames = json.loads(frame_result.stdout).get("frames", [])

        ordered = []
        for decode_index, frame in enumerate(raw_frames):
            timestamp_text = frame.get("best_effort_timestamp_time")
            timestamp = float(timestamp_text) if timestamp_text is not None else None
            ordered.append((timestamp, decode_index, frame))
        ordered.sort(key=lambda item: (
            item[0] is None,
            item[0] if item[0] is not None else item[1],
            item[1],
        ))

        frames = [
            {
                "frame_number": display_index,
                "timestamp_seconds": timestamp,
                "type": frame.get("pict_type"),
                "size_bytes": int(frame["pkt_size"]) if frame.get("pkt_size") else None,
            }
            for display_index, (timestamp, _decode_index, frame) in enumerate(ordered)
        ]
        return {
            "encoded_video": str(output_path.relative_to(Path(__file__).resolve().parent)),
            "g": g,
            "bf": bf,
            "frame_order": "presentation_timestamp",
            "frame_count": len(frames),
            "frame_type_counts": dict(Counter(frame["type"] for frame in frames)),
            "total_frame_packet_size_bytes": sum(
                frame["size_bytes"] or 0 for frame in frames
            ),
            "frames": frames,
        }
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        if sequence_path:
            sequence_path.unlink(missing_ok=True)
        raise
    except (ffmpeg.Error, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        if output_path:
            output_path.unlink(missing_ok=True)
        if sequence_path:
            sequence_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video.") from exc
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
        file.file.close()

To do all of this we have the following resources at our disposal:
The FFMPEG command line tool, that use ibavcodec, libavformat, libavfilter, libswscale...
What is already done in the repository, which is a homemade jpeg, with the following code:

import ffmpeg
import scipy
import pywt
import matplotlib.pyplot as plt
import  numpy as np
from PIL import Image

class ColorTranslator:
    def __init__(self, img_path, width, height, format="rawvideo", img_color="rgb24"):
        self.img_path = str(img_path)
        self.img_color = img_color
        self.format = format
        self.width = width
        self.height = height

    def rgb_to_yuv(self, output_path):
        output_path = str(output_path)
        (
            ffmpeg
            .input(self.img_path)
            .output(output_path, pix_fmt="yuv444p", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.img_color = "yuv444p"

    def yuv_to_rgb(self, output_path):
        output_path = str(output_path)
        size = f"{self.width}x{self.height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt="yuv444p", s=size, format=self.format)
            .output(output_path, pix_fmt="rgb24", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )

        self.img_path = output_path
        self.img_color = "rgb24"

    def resize(self, output_path, new_width, new_height):
        output_path = str(output_path)
        size = f"{new_width}x{new_height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt=self.img_color, s=size, format=self.format)
            .filter("scale", new_width, new_height)
            .output(output_path, pix_fmt=self.img_color, frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.width = new_width
        self.height = new_height

class DCTTranslator:
    def __init__(self, block8x8, quality):
        self.original = np.asarray(block8x8, dtype=float)
        if self.original.shape != (8, 8):
            raise ValueError("block8x8 must be an 8x8 array")

        self.block = self.original.copy()
        self.state = 0
        quality = max(1, min(int(quality), 100))
        scale = 5000 / quality if quality < 50 else 200 - 2 * quality

        self.Q_base = np.array([
            [16, 11, 10, 16, 24, 40, 51, 61],
            [12, 12, 14, 19, 26, 58, 60, 55],
            [14, 13, 16, 24, 40, 57, 69, 56],
            [14, 17, 22, 29, 51, 87, 80, 62],
            [18, 22, 37, 56, 68, 109, 103, 77],
            [24, 35, 55, 64, 81, 104, 113, 92],
            [49, 64, 78, 87, 103, 121, 120, 101],
            [72, 92, 95, 98, 112, 100, 103, 99],
        ])
        Q = np.floor((self.Q_base * scale + 50) / 100)
        self.Q = np.clip(Q, 1, 255).astype(int)

    def quantize(self):
        self.block = np.round(self.block / self.Q).astype(int)
        return self.block

    def dequantize(self):
        self.block = self.block * self.Q
        return self.block

    def encode(self):
        if self.state == 1:
            return self.block

        dct_block = scipy.fftpack.dct(
            scipy.fftpack.dct(self.block.T-128, norm="ortho").T,
            norm="ortho",
        )
        self.block = dct_block
        self.quantize()

        flat_coefficients = self.zigzag()
        self.block = self.runlengthencoder(flat_coefficients)
        self.state = 1
        return self.block

    def decode(self):
        if self.state == 0:
            return self.block

        flat_coefficients = self.runlengthdecoder(self.block)
        if len(flat_coefficients) != 64:
            raise ValueError("Encoded block must contain 64 coefficients")

        self.block = flat_coefficients
        self.block = np.asarray(self.inverse_zigzag(), dtype=float)
        self.dequantize()
        self.block = scipy.fftpack.idct(
            scipy.fftpack.idct(self.block.T, norm="ortho").T,
            norm="ortho",
        ) + 128
        self.state = 0
        return self.block

    def zigzag(self):

        values = []
        i = 0
        j = 0
        #Flags for proper traversal
        # Track direction of the diagonal movement (to know when to apply bounds)
        up = True
        while len(values) < 64:
            values.append(self.block[i][j])
            
            if up:
                if j == len(self.block[0])-1: #If at a bound, move down instead of diagonally
                    i += 1
                    up = False
                elif i == 0:
                    j += 1
                    up = False
                else:
                    i -= 1
                    j += 1

            else:
                if i == len(self.block)-1: #If at the bottom of the matrix, set up to True and go up
                    j += 1
                    up = True
                elif j == 0:
                    i += 1
                    up = True
                else: #Move diagonally down (up == False)
                    i += 1
                    j -= 1

            if i >= len(self.block) or j >= len(self.block[0]):
                break

        return values

    def inverse_zigzag(self):
        # Traverse in zig zag and put them linearly
        read_matrix =  [[0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0]]
        
        # Linear indices for traversal 
        i = 0
        j = 0
        #Flags for proper traversal
        # Track direction of the diagonal movement (to know when to apply bounds)

        set_values = 0 #Counts how many matrix values have already been set

        up = True
        while set_values < 64:
            read_matrix[i][j] = self.block[set_values]
            if up:
                if j == len(read_matrix[0])-1: #If at a bound, move down instead of diagonally
                    i += 1
                    up = False
                elif i == 0:
                    j += 1
                    up = False
                else:
                    i -= 1
                    j += 1

            else:
                if i == len(read_matrix)-1: #If at the bottom of the matrix, set up to True and go up
                    j += 1
                    up = True
                elif j == 0:
                    i += 1
                    up = True
                else: #Move diagonally down (up == False)
                    i += 1
                    j -= 1

            set_values+=1

            if i >= len(read_matrix) or j >= len(read_matrix[0]):
                break

        return read_matrix #Contains the ordered list of the dct coefficients

    def runlengthencoder(self, val_list):
        output = [] #The size will input be the amount of unique elements * 2
        i = 0
        while (i in range(len(val_list))):
            j = i
            counter = 0
            #print("i", i)
            while (j in range(len(val_list)) and val_list[i] == val_list[j]): #Second loop to check if next values are the same as the reference value val[i]
                j+=1
                counter+=1
            output.append(val_list[i]) #First store value
            output.append(counter) # Then store repetitions
            i = j
        return output

    def runlengthdecoder(self, val_list):
        output = []
        i = 0
        while i in range(len(val_list)):
            #First get amount
            amount = val_list[i+1]
            #Value to repeat
            num = val_list[i]
            for j in range(amount):
                output.append(num) #Appends num amount times
            i += 2
        return output

class JPEG:
    def __init__(self, file_path, quality):
        self.file_path = file_path
        self.quality = quality

        grayscale = Image.open(file_path).convert("L")
        self.image = np.asarray(grayscale, dtype=float)

        height, width = self.image.shape
        padded_height = ((height + 7) // 8) * 8
        padded_width = ((width + 7) // 8) * 8

        self.padded_image = np.zeros((padded_height, padded_width), dtype=float)
        self.padded_image[:height, :width] = self.image

        self.rows = padded_height // 8
        self.cols = padded_width // 8
        self.blocks = np.empty((self.rows, self.cols, 8, 8), dtype=float)
        self.translators = None

    def create_blocks(self):
        self.translators = np.empty((self.rows, self.cols), dtype=object)

        for row in range(self.rows):
            for col in range(self.cols):
                y = row * 8
                x = col * 8
                block = self.padded_image[y:y + 8, x:x + 8].copy()

                self.blocks[row, col] = block
                self.translators[row, col] = DCTTranslator(block, self.quality)

    def encode(self):
        if self.translators is None:
            self.create_blocks()

        self.encoded_blocks = np.empty((self.rows, self.cols), dtype=object)

        for row in range(self.rows):
            for col in range(self.cols):
                encoded = self.translators[row, col].encode()
                self.encoded_blocks[row, col] = encoded

    def decode(self):
        if self.translators is None:
            raise RuntimeError("Call create_blocks() or encode() before decode()")

        reconstructed = np.zeros_like(self.padded_image, dtype=float)

        for row in range(self.rows):
            for col in range(self.cols):
                block = self.translators[row, col].decode()
                y = row * 8
                x = col * 8

                reconstructed[y:y + 8, x:x + 8] = block
                self.blocks[row, col] = block

        height, width = self.image.shape
        return np.clip(reconstructed[:height, :width], 0, 255).astype(np.uint8)

    def encoded_block_bits(self, encoded):
        bits = 0

        for i in range(0, len(encoded), 2):
            value = int(encoded[i])
            count = int(encoded[i + 1])

            value_bits = max(1, abs(value).bit_length())
            count_bits = max(1, count.bit_length())
            bits += value_bits + count_bits

        return bits

    def encoded_image_bits(self):
        total = 0

        for row in range(self.rows):
            for col in range(self.cols):
                encoded = self.encoded_blocks[row, col]
                total += self.encoded_block_bits(encoded)

        return total


class DiscreteWaveletTransform:
    def __init__(self, wavelet="db2"):
        self.wavelet = wavelet

    def encode(self, image):
        return pywt.dwt2(image, self.wavelet)        # (LL, (LH, HL, HH))

    def decode(self, coeffs):
        return pywt.idwt2(coeffs, self.wavelet)

    def plot(self, coeffs, path="wavelet_subbands.png"):
        LL, (LH, HL, HH) = coeffs
        titles = ["LL (Aproximació)", "LH (Detall horitzontal)",
                  "HL (Detall vertical)", "HH (Detall diagonal)"]
        fig, axes = plt.subplots(1, 4, figsize=(12, 3))
        for ax, sb, t in zip(axes, [LL, LH, HL, HH], titles):
            ax.imshow(sb, interpolation="nearest", cmap=plt.cm.gray)
            ax.set_title(t, fontsize=10)
            ax.set_xticks([]); ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(path, dpi=300, bbox_inches="tight")
        plt.close(fig)

This code is from first_seminar.py

The following libraries are already part of the library:
    contourpy==1.4.0
    cycler==0.12.1
    ffmpeg-python==0.2.0
    fonttools==4.69.0
    future==1.0.0
    ImageIO==2.38.2
    kiwisolver==1.5.1
    lazy-loader==0.6
    matplotlib==3.11.2
    networkx==3.7
    numpy==2.5.5
    packaging==26.4
    pillow==13.0.0
    pyparsing==3.3.3
    python-dateutil==4.0.0
    PyWavelets==1.10.0
    scikit-image==0.26.0
    scipy==1.18.1
    tifffile==2026.11.26
    tzdata==2026.6

The repo is organized in this way:
.
./tests_sem2.py
./.DS_Store
./AI_CONTEXT.md
./second_seminar.py
./__pycache__
./__pycache__/first_seminar.cpython-312.pyc
./__pycache__/main.cpython-313.pyc
./__pycache__/first_seminar.cpython-313.pyc
./__pycache__/DCT_process.cpython-313.pyc
./__pycache__/second_seminar.cpython-313.pyc
./__pycache__/Exercise5Functions.cpython-313.pyc
./.gitignore
./first_seminar.py
./main.py
./outputs
./outputs/square.yuv
./outputs/.DS_Store
./outputs/sem1
./outputs/sem1/square.yuv
./outputs/sem1/square_yuv.mp4
./outputs/sem1/ffmpeg-version.png
./outputs/sem1/AI_REVIEW.md
./outputs/sem1/dct_quality_checkerboard.html
./outputs/sem1/ffmpeg-codecs.png
./outputs/sem1/ex6_screenshot.png
./outputs/sem1/square_rgb.mp4
./outputs/sem1/dct_quality_constant.html
./outputs/sem1/encoder_sweep
./outputs/sem1/encoder_sweep/x264_q28.mp4
./outputs/sem1/encoder_sweep/svt-av1_q40.mp4
./outputs/sem1/encoder_sweep/mjpeg_q15_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q15.jpg
./outputs/sem1/encoder_sweep/x265_q28.mp4
./outputs/sem1/encoder_sweep/gray.png
./outputs/sem1/encoder_sweep/x265_q23_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q50.mp4
./outputs/sem1/encoder_sweep/mjpeg_q10.jpg
./outputs/sem1/encoder_sweep/x264_q35_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q5_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q30_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q20_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q20.mp4
./outputs/sem1/encoder_sweep/mjpeg_q20_dec.png
./outputs/sem1/encoder_sweep/x264_q45_dec.png
./outputs/sem1/encoder_sweep/x265_q28_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q40_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q50_dec.png
./outputs/sem1/encoder_sweep/x264_q18_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q31_dec.png
./outputs/sem1/encoder_sweep/svt-av1_q30.mp4
./outputs/sem1/encoder_sweep/mjpeg_q5.jpg
./outputs/sem1/encoder_sweep/x265_q35_dec.png
./outputs/sem1/encoder_sweep/x265_q45.mp4
./outputs/sem1/encoder_sweep/x264_q23_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q2_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q2.jpg
./outputs/sem1/encoder_sweep/svt-av1_q63_dec.png
./outputs/sem1/encoder_sweep/x264_q45.mp4
./outputs/sem1/encoder_sweep/svt-av1_q63.mp4
./outputs/sem1/encoder_sweep/x264_q23.mp4
./outputs/sem1/encoder_sweep/x264_q35.mp4
./outputs/sem1/encoder_sweep/x265_q18.mp4
./outputs/sem1/encoder_sweep/mjpeg_q20.jpg
./outputs/sem1/encoder_sweep/x264_q18.mp4
./outputs/sem1/encoder_sweep/x265_q35.mp4
./outputs/sem1/encoder_sweep/mjpeg_q10_dec.png
./outputs/sem1/encoder_sweep/x265_q18_dec.png
./outputs/sem1/encoder_sweep/x265_q45_dec.png
./outputs/sem1/encoder_sweep/mjpeg_q31.jpg
./outputs/sem1/encoder_sweep/x264_q28_dec.png
./outputs/sem1/encoder_sweep/x265_q23.mp4
./outputs/sem1/square.rgb
./outputs/sem1/dct_quality_gradient.html
./outputs/sem1/compression_comparison
./outputs/sem1/compression_comparison/square_gray.png
./outputs/sem1/compression_comparison/ffmpeg_gray_q15.jpg
./outputs/sem1/compression_comparison/ffmpeg_gray_q10.jpg
./outputs/sem1/compression_comparison/dct_rle_q75.png
./outputs/sem1/compression_comparison/ffmpeg_q15.jpg
./outputs/sem1/compression_comparison/ffmpeg_gray_q5.jpg
./outputs/sem1/compression_comparison/ffmpeg_gray_q2.jpg
./outputs/sem1/compression_comparison/compression_comparison.png
./outputs/sem1/compression_comparison/ffmpeg_gray_q8.jpg
./outputs/sem1/compression_comparison/dct_rle_q50.png
./outputs/sem1/compression_comparison/ffmpeg_q2.jpg
./outputs/sem1/compression_comparison/ffmpeg_gray_q20.jpg
./outputs/sem1/compression_comparison/dct_rle_q25.png
./outputs/sem1/compression_comparison/ffmpeg_gray_q25.jpg
./outputs/sem1/compression_comparison/ffmpeg_gray_q31.jpg
./outputs/sem1/compression_comparison/ffmpeg_q31_gray.jpg
./outputs/square_rgb.mp4
./outputs/square.rgb
./outputs/sem2
./outputs/sem2/da161ce1b2f243bd8fb11a9d4fc97f5f_520x360_yuv444p.mp4
./outputs/sem2/img_1.png
./outputs/sem2/aa5d7ff8dc1f4f95913daaaa08ac1735_360x160_yuv422p.mp4
./outputs/sem2/bbb_g12_bf2_fb73e852f6db487d9497a9d030719b02.mp4
./outputs/sem2/img_2.png
./outputs/sem2/img_3.png
./outputs/sem2/ex1_context_vs_nocontext.py
./outputs/sem2/img_4.png
./outputs/sem2/097b79850c664bef8ae49004fe65a0c0_520x360_yuv420p.mp4
./outputs/sem2/bunny_640x360.mp4
./outputs/sem2/claude.py
./outputs/sem2/bbb_g6_bf0_b422d0eda686470fa25b36939af63643.mp4
./outputs/sem2/REPORT.md
./outputs/sem2/bbb_g6_bf0_43df25a7fe574a619b6900581448e321.mp4
./outputs/sem2/eb3486c924ce48848175acdfa01f2d6e_520x360_yuv422p.mp4
./outputs/sem2/img.png
./outputs/sem2/response_encodeBBB_g12_bf2.json
./outputs/sem2/__pycache__
./outputs/sem2/__pycache__/claude.cpython-313.pyc
./outputs/sem2/28595d973c394f348091fb351e6381a3_360x160_yuv444p.mp4
./outputs/sem2/bbb_g12_bf2_3875707579d040e8ad030df3e0fe54c7.mp4
./outputs/sem2/bbb_g12_bf2_e6f06a0acade47f3a0565e78b2638e26.mp4
./outputs/sem2/9266c8c264db434580fac488a9585c52_680x520_yuv420p.mp4
./outputs/sem2/bbb_20s_9716c48fb59d4a9484860837afaa6f9b.mp4
./outputs/sem2/a45065ad86c14b58841207cbc05ae456_320x180_yuv420p.mp4
./outputs/sem2/bbb_g1_bf0_e1d54e887c3644a1bfd0a7563450a438.mp4
./outputs/sem2/bbb_g12_bf2_a2051ac9598148f4a7a2832d78cae583.mp4
./outputs/sem2/PROMPTS.md
./outputs/sem2/357247bb59cf4ec883302f37bbea80c8_320x160_yuv420p.mp4
./outputs/sem2/video_320x180_yuv420p_4310f7d2706944c6bca9878ae6b6edf1.mp4
./outputs/sem2/response_encodeBBB_g6_bf0.json
./outputs/sem2/6aec0c909bbb4645878d00bfbd06766b_360x160_yuv420p.mp4
./outputs/sem2/gop_compare
./outputs/sem2/gop_compare/gop1_bf0.mp4
./outputs/sem2/yuv_histogram_076588d6431149129ff5d1f6c1cb5842.mp4
./outputs/sem2/macroblocks_motion_a60a89743eaf40bb9d2c47d7fbf8ef1f.mp4
./outputs/sem2/bbb_g12_bf2_8453d4adfc634f04bfc86afa8f54f8c4.mp4
./.idea
./.idea/copilotDiffState.xml
./.idea/inspectionProfiles
./.idea/inspectionProfiles/profiles_settings.xml
./.idea/inspectionProfiles/Project_Default.xml
./.idea/VideoEncodingExercises.iml
./.idea/vcs.xml
./.idea/.gitignore
./.idea/workspace.xml
./.idea/modules.xml
./.idea/misc.xml
./media
./media/big_buck_bunny_1080p_stereo.avi
./media/BigBuckBunny_320x180.mp4
./media/square.png

Where the most important folders are the media folders, as the media inputs are supplied there, the /output/sem3 folder, where the outputs should go to.
All code will be done in third_seminar.py
Most of the compression will be done with the BigBuckBunny_1080p_stereo.avi
The compression of our system is to be tested with BigBuckBunny_320x180.mp4, since it is more compressed

It is important to keep in mind that all the classes or functions created will be used together. 

All the done classes will stay, so do not delete something that was already accepted when creating a new function without asking.
Many exercises will be endpoints, add them to the structure of second_seminar.py.
