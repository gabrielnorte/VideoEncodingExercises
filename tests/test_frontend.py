from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_frontend_is_served_from_api_root():
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Video Encoding Studio" in response.text


def test_frontend_assets_are_served():
    for asset, content_type in (
        ("app.js", "javascript"),
        ("style.css", "text/css"),
    ):
        response = client.get(f"/static/{asset}")

        assert response.status_code == 200
        assert content_type in response.headers["content-type"]


def test_processing_history_is_exposed_and_capped_at_15():
    response = client.get("/processing-history")

    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 15
    assert isinstance(body["entries"], list)


def test_processing_history_keeps_only_the_latest_15_entries():
    client.delete("/processing-history")
    from app.history import add_output

    for number in range(16):
        add_output(
            workflow="/convert-codec",
            content=f"test-output-{number}".encode(),
            media_type="video/mp4",
        )

    response = client.get("/processing-history")
    entries = response.json()["entries"]
    assert len(entries) == 15
    assert entries[0]["filename"].startswith("convert-codec_")
    assert entries[0]["filename"].endswith(".mp4")
    assert entries[-1]["filename"].startswith("convert-codec_")

    download = client.get(entries[0]["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("video/mp4")
    assert download.content == b"test-output-15"

    client.delete("/processing-history")


def test_image_history_filename_uses_workflow_and_media_extension():
    from app.history import add_output

    client.delete("/processing-history")
    entry = add_output(
        workflow="/image/resize",
        content=b"png-data",
        media_type="image/png",
    )

    assert entry["filename"].startswith("image-resize_")
    assert entry["filename"].endswith(".png")

    client.delete("/processing-history")


def test_startup_cleanup_removes_stale_history_files(tmp_path, monkeypatch):
    from app import history

    stale_file = tmp_path / "orphaned-output.mp4"
    stale_file.write_bytes(b"old output")
    monkeypatch.setattr(history, "HISTORY_DIR", tmp_path)

    history.clean_history_storage()

    assert not stale_file.exists()

