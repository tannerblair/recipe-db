import io

from PIL import Image

from app import images
from app.config import settings


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_get_photo_rejects_invalid_name(client):
    response = client.get("/photos/not-a-uuid.jpg")
    assert response.status_code == 404


def test_get_photo_rejects_traversal(client):
    response = client.get("/photos/..%2F..%2Fetc%2Fpasswd")
    assert response.status_code == 404


def test_get_photo_404s_when_missing(client):
    response = client.get("/photos/00000000-0000-0000-0000-000000000000.jpg")
    assert response.status_code == 404


def test_get_photo_serves_existing_file(client, engine):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (0, 0, 0)).save(buf, format="JPEG")
    relative_path = images.save_upload(buf.getvalue())
    name = relative_path.split("/", 1)[1]

    response = client.get(f"/photos/{name}")

    assert response.status_code == 200
    assert response.content == (settings.data_dir / relative_path).read_bytes()
