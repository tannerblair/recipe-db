import io

import pytest
from PIL import Image

from app import images
from app.config import settings


@pytest.fixture()
def photo_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    buf = io.BytesIO()
    Image.new("RGB", (400, 200), (200, 50, 50)).save(buf, format="JPEG")
    return images.save_upload(buf.getvalue())


def test_save_upload_returns_photos_relative_uuid_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    buf = io.BytesIO()
    Image.new("RGB", (100, 50), (10, 20, 30)).save(buf, format="JPEG")

    relative_path = images.save_upload(buf.getvalue())

    assert images.resolve_photo_path(relative_path) == tmp_path / relative_path
    assert (tmp_path / relative_path).is_file()
    saved = Image.open(tmp_path / relative_path)
    assert saved.format == "JPEG"
    assert saved.size == (100, 50)


def test_crop_and_rotate_returns_photos_relative_uuid_path(photo_path):
    result_path = images.crop_and_rotate(photo_path, box=(0, 0, 100, 50), angle=0)

    assert images.resolve_photo_path(result_path) == settings.data_dir / result_path
    saved = Image.open(settings.data_dir / result_path)
    assert saved.format == "JPEG"


def test_crop_and_rotate_90_swaps_dimensions(photo_path):
    result_path = images.crop_and_rotate(photo_path, box=(0, 0, 200, 400), angle=90)
    saved = Image.open(settings.data_dir / result_path)
    assert saved.size == (200, 400)


def test_crop_and_rotate_produces_correct_crop_size(photo_path):
    result_path = images.crop_and_rotate(photo_path, box=(10, 10, 110, 60), angle=0)
    saved = Image.open(settings.data_dir / result_path)
    assert saved.size == (100, 50)


def test_crop_and_rotate_clamps_out_of_bounds_box(photo_path):
    result_path = images.crop_and_rotate(photo_path, box=(-50, -50, 5000, 5000), angle=0)
    saved = Image.open(settings.data_dir / result_path)
    assert saved.size == (400, 200)


def test_crop_and_rotate_180_keeps_dimensions(photo_path):
    result_path = images.crop_and_rotate(photo_path, box=(0, 0, 400, 200), angle=180)
    saved = Image.open(settings.data_dir / result_path)
    assert saved.size == (400, 200)


def test_crop_and_rotate_rejects_non_90_multiple_angle(photo_path):
    with pytest.raises(ValueError):
        images.crop_and_rotate(photo_path, box=(0, 0, 100, 100), angle=45)


def test_resolve_photo_path_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    with pytest.raises(ValueError):
        images.resolve_photo_path("photos/../../etc/passwd")


def test_resolve_photo_path_rejects_bad_filename(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    with pytest.raises(ValueError):
        images.resolve_photo_path("photos/not-a-uuid.jpg")


def test_crop_and_rotate_missing_source_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    with pytest.raises(ValueError):
        images.crop_and_rotate(
            "photos/00000000-0000-0000-0000-000000000000.jpg", box=(0, 0, 10, 10)
        )
