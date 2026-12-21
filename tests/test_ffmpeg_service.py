"""API <-> FFmpeg-service integration tests (no Docker needed).

The real ffmpeg_ex5/server.py runs in a thread on localhost and FFMPEG_URL
points the API at it, exactly like docker-compose does with http://ffmpeg:8080.
"""
import importlib.util
import io
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

SERVER_PY = Path(__file__).resolve().parent.parent / "ffmpeg_ex5" / "server.py"

pytestmark = [
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed"),
    pytest.mark.skipif(not SERVER_PY.exists(), reason="ffmpeg_ex5/server.py not available"),
]

client = TestClient(app)


@pytest.fixture(scope="module")
def server_module():
    spec = importlib.util.spec_from_file_location("ffmpeg_server", SERVER_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def service(server_module, monkeypatch):
    """Start the FFmpeg HTTP server and point the API at it; yields its base URL."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), server_module.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("FFMPEG_URL", url)
    yield url
    server.shutdown()
    server.server_close()


def _upload(data):
    return {"file": ("img.png", data, "image/png")}


def _pixels(content):
    return np.asarray(Image.open(io.BytesIO(content)).convert("RGB"), dtype=int)


# ---------------- the FFmpeg HTTP server itself ----------------

def test_server_health_and_version(service):
    assert httpx.get(service + "/health").json() == {"status": "ok"}
    assert httpx.get(service + "/version").text.startswith("ffmpeg version")


def test_server_resize_returns_png(service, stripes_png):
    r = httpx.post(service + "/resize", params={"width": 20, "height": 10}, content=stripes_png)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size == (20, 10)


@pytest.mark.parametrize(
    "path, params",
    [
        ("/resize", {"width": 0, "height": 10}),
        ("/resize", {"width": "abc", "height": 10}),
        ("/resize", {"height": 10}),
        ("/resize", {"width": 9000, "height": 10}),
        ("/chroma", {"subsampling": "4:1:1"}),
        ("/chroma", {}),
    ],
)
def test_server_rejects_bad_parameters(service, stripes_png, path, params):
    assert httpx.post(service + path, params=params, content=stripes_png).status_code == 400


def test_server_error_cases(service):
    assert httpx.post(service + "/resize", params={"width": 5, "height": 5}, content=b"not an image").status_code == 422
    assert httpx.post(service + "/resize", params={"width": 5, "height": 5}, content=b"").status_code == 400
    assert httpx.post(service + "/nope", content=b"x").status_code == 404
    assert httpx.get(service + "/nope").status_code == 404


# ---------------- the API really goes through the container ----------------

def test_version_endpoint_reports_remote_backend(service):
    body = client.get("/ffmpeg/version").json()
    assert body["backend"] == "remote" and body["service_url"] == service
    assert body["version"].startswith("ffmpeg version")


def test_version_endpoint_reports_local_backend_without_service(monkeypatch):
    monkeypatch.delenv("FFMPEG_URL", raising=False)
    assert client.get("/ffmpeg/version").json()["backend"] == "local"


def test_resize_goes_through_the_service(service, stripes_png, capfd):
    r = client.post("/image/resize", files=_upload(stripes_png), data={"width": 20, "height": 10})
    assert r.status_code == 200
    assert r.headers["x-ffmpeg-backend"] == "remote"
    assert Image.open(io.BytesIO(r.content)).size == (20, 10)
    assert "POST /resize?width=20&height=10" in capfd.readouterr().err  # logged by the service


@pytest.mark.parametrize("mode", ["4:4:4", "4:2:2", "4:2:0"])
def test_chroma_through_service_equals_local_result(service, stripes_png, monkeypatch, mode):
    remote = client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": mode})
    assert remote.status_code == 200 and remote.headers["x-ffmpeg-backend"] == "remote"
    monkeypatch.delenv("FFMPEG_URL")
    local = client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": mode})
    assert local.headers["x-ffmpeg-backend"] == "local"
    assert np.array_equal(_pixels(remote.content), _pixels(local.content))


def test_validation_errors_still_come_from_the_api(service):
    r = client.post("/image/resize", files=_upload(b"not an image"), data={"width": 5, "height": 5})
    assert r.status_code == 415


# ---------------- failure mode ----------------

def test_api_returns_502_when_service_is_down(monkeypatch, stripes_png):
    monkeypatch.setenv("FFMPEG_URL", "http://127.0.0.1:9")  # nothing listens here
    r = client.post("/image/resize", files=_upload(stripes_png), data={"width": 8, "height": 8})
    assert r.status_code == 502 and "unreachable" in r.json()["detail"]
    assert client.get("/ffmpeg/version").status_code == 502
    assert client.post("/image/chroma", files=_upload(stripes_png), data={"subsampling": "4:2:0"}).status_code == 502
