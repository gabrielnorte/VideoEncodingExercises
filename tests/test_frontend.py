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

