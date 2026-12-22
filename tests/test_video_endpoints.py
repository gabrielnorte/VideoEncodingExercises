"""Smoke tests for the seminar 2 / 3 video endpoints exposed by the Docker API.

A tiny test clip (video + audio) is generated with FFmpeg, so no media file is needed.
Generated videos go to a temporary folder, not to outputs/.
"""
import json
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

import second_seminar
import third_seminar
from app.main import app

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

client = TestClient(app)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("clip") / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", "testsrc=size=320x180:rate=12:duration=2",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
        check=True,
    )
    return path


@pytest.fixture(autouse=True)
def _tmp_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(second_seminar, "OUTPUT_DIR", tmp_path / "sem2")
    monkeypatch.setattr(third_seminar, "OUTPUT_DIR", tmp_path / "sem3")


def _post(path, clip, **data):
    with open(clip, "rb") as f:
        return client.post(path, files={"file": ("clip.mp4", f, "video/mp4")}, data=data)


def _probe(response):
    return json.loads(response.headers["x-ffprobe-json"])


def test_all_video_routes_are_registered():
    paths = set(client.get("/openapi.json").json()["paths"])
    assert {"/resolution", "/chroma-subsample", "/package-bbb", "/track-counter",
            "/macroblocks-motion-vectors", "/yuv-histogram", "/video-info",
            "/encode-bbb", "/encoded-video/{filename}", "/video-capabilities",
            "/convert-codec", "/compare-codecs", "/encoding-ladder",
            "/encoding-ladder/dash", "/encoding-ladder/dash/{package_id}/player",
            "/encoding-ladder/dash/{package_id}/{asset_name}",
            "/encoding-ladder/dash-player.js"} <= paths
    # the original Docker endpoints are still there
    assert {"/health", "/ffmpeg/version", "/image/resize", "/image/chroma",
            "/color/rgb-to-yuv", "/dwt/jpeg-battle"} <= paths


def test_video_info_returns_standalone_json_metadata(clip):
    r = _post("/video-info", clip)
    assert r.status_code == 200
    body = r.json()
    for key in ("codec", "profile", "level", "bitrate_bps", "fps",
                "pixel_format", "width", "height", "duration_seconds"):
        assert key in body
    assert body["codec"] == "h264"
    assert body["width"] == 320 and body["height"] == 180
    assert body["fps"] == pytest.approx(12.0, rel=0.02)


def test_resolution_change_returns_video_and_five_metadata_fields(clip):
    r = _post("/resolution", clip, width=160, height=90)
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    video = _probe(r)["streams"][0]
    assert (video["width"], video["height"]) == (160, 90)
    for key in ("codec_name", "profile", "level", "bit_rate", "pix_fmt"):
        assert key in video


@pytest.mark.parametrize("pix_fmt", ["yuv420p", "yuv422p", "yuv444p"])
def test_chroma_subsampling(clip, pix_fmt):
    r = _post("/chroma-subsample", clip, pixel_format=pix_fmt)
    assert r.status_code == 200
    assert _probe(r)["streams"][0]["pix_fmt"] == pix_fmt


def test_chroma_subsampling_rejects_unknown_format(clip):
    assert _post("/chroma-subsample", clip, pixel_format="rgb24").status_code == 400


def test_package_bbb_has_one_video_and_three_audio_tracks(clip):
    r = _post("/package-bbb", clip)
    assert r.status_code == 200
    codecs = [s["codec_name"] for s in _probe(r)["streams"]]
    assert codecs == ["h264", "aac", "mp3", "ac3"]


def test_track_counter(clip):
    r = _post("/track-counter", clip)
    assert r.status_code == 200
    body = r.json()
    assert body["total_tracks"] == 2
    assert body["track_counts"] == {"video": 1, "audio": 1}
    assert [t["codec_name"] for t in body["tracks"]] == ["h264", "aac"]


def test_track_counter_rejects_non_mp4(clip):
    with open(clip, "rb") as f:
        r = client.post("/track-counter", files={"file": ("clip.avi", f, "video/avi")})
    assert r.status_code == 415


def test_macroblocks_motion_vectors(clip):
    r = _post("/macroblocks-motion-vectors", clip, duration_seconds=1)
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"


def test_yuv_histogram(clip):
    r = _post("/yuv-histogram", clip, duration_seconds=1)
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"


def test_encode_bbb_returns_frame_type_sequence(clip):
    r = _post("/encode-bbb", clip, g=6, bf=0)
    assert r.status_code == 200
    body = r.json()
    assert body["g"] == 6 and body["bf"] == 0
    assert body["frame_count"] == len(body["frames"]) > 0
    assert body["frames"][0]["type"] == "I"
    assert set(body["frame_type_counts"]) <= {"I", "P", "B"}
    assert body["encoded_video_url"].startswith("/encoded-video/")
    download = client.get(body["encoded_video_url"])
    assert download.status_code == 200
    assert download.headers["content-type"] == "video/mp4"
    assert len(download.content) > 0


def test_encoded_video_download_rejects_path_traversal():
    assert client.get("/encoded-video/..%2Fsecret.mp4").status_code == 404


def test_video_capabilities_reports_core_and_optional_features():
    r = client.get("/video-capabilities")
    assert r.status_code == 200
    body = r.json()
    assert all(body["required_for_s2"].values())
    assert body["optional_for_s3"]["libvmaf"]
    assert set(body["optional_for_s3"]) == {"vp8", "vp9", "h265", "av1", "libvmaf"}


@pytest.mark.parametrize("codec", ["vp8", "vp9", "h265", "av1"])
def test_convert_codec_matrix(clip, codec):
    capabilities = client.get("/video-capabilities").json()
    if not capabilities["optional_for_s3"][codec]:
        pytest.skip(f"FFmpeg encoder for {codec} is not available in this image")
    r = _post("/convert-codec", clip, codec=codec)
    assert r.status_code == 200
    if codec == "vp8":
        assert r.headers["content-type"] == "video/x-matroska"
    else:
        assert r.headers["content-type"] == "video/mp4"


def test_compare_codecs_checks_libvmaf_and_encoder_support(clip):
    capabilities = client.get("/video-capabilities").json()
    all_codecs = all(
        capabilities["optional_for_s3"][name]
        for name in ("vp8", "vp9", "h265", "av1")
    )
    if all_codecs:
        r = _post("/compare-codecs", clip, duration_seconds=1)
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["results"]) == 4
        expected_metric = "vmaf" if capabilities["optional_for_s3"]["libvmaf"] else "psnr"
        assert body["quality_metric"] == expected_metric
        assert all(result["quality_metric"] == expected_metric for result in body["results"])
    else:
        r = _post("/compare-codecs", clip, duration_seconds=1)
        assert r.status_code == 503


def test_convert_codec_rejects_unknown_codec(clip):
    assert _post("/convert-codec", clip, codec="mpeg2").status_code == 422


def test_dash_packages_ladder_and_serves_player_and_quality_recording(clip):
    renditions = []
    third_seminar.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ladder = {
        "renditions": renditions,
    }
    for name, width, height, bitrate in (
        ("1080p", 1920, 1080, 5000),
        ("720p", 1280, 720, 2500),
        ("480p", 854, 480, 1000),
        ("360p", 640, 360, 600),
    ):
        filename = f"encoding_ladder_{name}_{uuid.uuid4().hex}.mp4"
        shutil.copyfile(clip, third_seminar.OUTPUT_DIR / filename)
        renditions.append({
            "name": name,
            "width": width,
            "height": height,
            "bitrate_kbps": bitrate,
            "filename": filename,
        })

    response = client.post("/encoding-ladder/dash", json=ladder)
    assert response.status_code == 200, response.text
    package = response.json()
    assert package["rendition_count"] == 4
    assert package["video_codec"] == "h264"

    manifest = client.get(package["manifest_url"])
    assert manifest.status_code == 200
    assert manifest.headers["content-type"].startswith("application/dash+xml")
    mpd = ET.fromstring(manifest.content)
    namespace = {"dash": "urn:mpeg:dash:schema:mpd:2011"}
    video_set = mpd.find(".//dash:AdaptationSet[@contentType='video']", namespace)
    assert video_set is not None
    assert len(video_set.findall("dash:Representation", namespace)) == 4
    assert "avc1" in manifest.text

    player = client.get(package["player_url"])
    assert player.status_code == 200
    assert "Auto (adaptive)" in player.text
    assert "Start recording" in player.text
    assert "quality-changes.json" in player.text
    assert "elapsed_seconds" in player.text
    player_library = client.get("/encoding-ladder/dash-player.js")
    assert player_library.status_code == 200
    assert player_library.headers["content-type"].startswith("application/javascript")
    assert len(player_library.content) > 500_000


def test_dash_rejects_untrusted_rendition_filename():
    response = client.post("/encoding-ladder/dash", json={
        "renditions": [{
            "name": "1080p",
            "width": 1920,
            "height": 1080,
            "bitrate_kbps": 5000,
            "filename": "../secret.mp4",
        }] * 4,
    })
    assert response.status_code == 422
