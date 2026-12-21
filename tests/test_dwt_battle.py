import importlib.util
import io
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
SERVER = Path(__file__).resolve().parents[1] / "ffmpeg_ex5" / "server.py"
client = TestClient(app)

@pytest.fixture
def ffmpeg_service(monkeypatch):
    spec = importlib.util.spec_from_file_location("battle_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server = ThreadingHTTPServer(("127.0.0.1", 0), module.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("FFMPEG_URL", url)
    yield
    server.shutdown(); server.server_close(); thread.join(timeout=2)

def _image():
    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, (96, 96, 3), dtype=np.uint8)
    stream = io.BytesIO(); Image.fromarray(arr).save(stream, format="PNG")
    return stream.getvalue()

def test_dwt_battle_endpoint_returns_both_metrics_and_subbands(ffmpeg_service):
    response = client.post("/dwt/jpeg-battle", files={"file": ("noise.png", _image(), "image/png")}, data={"target_size_bytes": 12000})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body["dwt"]["subbands"]) == {"LL", "LH", "HL", "HH"}
    for codec in ("jpeg", "jpeg2000"):
        assert body["comparison"]["codecs"][codec]["size_bytes"] > 0
        assert body["comparison"]["codecs"][codec]["ssim"] is not None
        assert "psnr_db" in body["comparison"]["codecs"][codec]

def test_dwt_battle_rejects_too_small_target():
    response = client.post("/dwt/jpeg-battle", files={"file": ("x.png", _image(), "image/png")}, data={"target_size_bytes": 10})
    assert response.status_code == 422
