import io
import re

from PIL import Image

from app import images
from app.config import settings
from app.main import build_static_hashes, make_static_url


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


def test_index_versions_static_assets(client):
    response = client.get("/")

    assert response.status_code == 200
    body = response.text
    assert re.search(r"/static/app\.js\?v=[0-9a-f]{8}", body)
    assert re.search(r"/static/style\.css\?v=[0-9a-f]{8}", body)


def test_static_url_falls_back_for_missing_file():
    static_url = make_static_url({})

    assert static_url("does-not-exist.js") == "/static/does-not-exist.js"


def test_build_static_hashes_returns_empty_for_missing_dir(tmp_path):
    assert build_static_hashes(tmp_path / "nope") == {}
