import io

from PIL import Image

from app import export, images
from app.config import settings
from app.models import Cookbook, Recipe


def _make_png_bytes(color=(0, 128, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), color).save(buf, format="PNG")
    return buf.getvalue()


def _seed_with_photos(session):
    """A cookbook with a cover plus a recipe with a thumbnail and a source photo.
    Returns the set of referenced relative paths."""
    cover_path = images.save_upload(_make_png_bytes((10, 20, 30)))
    cookbook = Cookbook(title="Soups Book", author="Some Author", cover_image=cover_path)
    session.add(cookbook)
    session.commit()
    session.refresh(cookbook)

    thumb_path = images.save_upload(_make_png_bytes((40, 50, 60)))
    source_path = images.save_upload(_make_png_bytes((70, 80, 90)))
    recipe = Recipe(
        cookbook_id=cookbook.id,
        title="Tomato Soup",
        thumbnail=thumb_path,
        source_photos=[source_path],
    )
    session.add(recipe)
    session.commit()

    return {cover_path, thumb_path, source_path}


def _photos_on_disk() -> set[str]:
    photos_dir = settings.data_dir / "photos"
    if not photos_dir.is_dir():
        return set()
    return {f"photos/{p.name}" for p in photos_dir.iterdir() if p.is_file()}


def test_referenced_photo_paths_covers_covers_thumbnails_and_sources(session):
    referenced = _seed_with_photos(session)
    assert export.referenced_photo_paths(session) == referenced


def test_cleanup_deletes_exactly_the_orphans(client, session):
    referenced = _seed_with_photos(session)

    # Orphans: files in the photos dir that no DB row references (e.g. leftovers
    # from crops, replaced covers, deleted recipes).
    orphan_a = images.save_upload(_make_png_bytes((1, 2, 3)))
    orphan_b = images.save_upload(_make_png_bytes((4, 5, 6)))
    assert _photos_on_disk() == referenced | {orphan_a, orphan_b}

    resp = client.post("/settings/cleanup-photos", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/settings?photos_removed=2"

    assert _photos_on_disk() == referenced
    for path in referenced:
        assert (settings.data_dir / path).is_file()
    assert not (settings.data_dir / orphan_a).exists()
    assert not (settings.data_dir / orphan_b).exists()


def test_cleanup_with_nothing_to_delete_is_a_noop(client, session):
    referenced = _seed_with_photos(session)

    resp = client.post("/settings/cleanup-photos", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/settings?photos_removed=0"
    assert _photos_on_disk() == referenced


def test_cleanup_with_missing_photos_dir_is_a_noop(client):
    # Fresh data_dir: no photos directory exists at all.
    assert not (settings.data_dir / "photos").exists()

    resp = client.post("/settings/cleanup-photos", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/settings?photos_removed=0"
    assert not (settings.data_dir / "photos").exists()


def test_cleanup_never_touches_files_outside_photos_dir(client, session):
    _seed_with_photos(session)
    orphan = images.save_upload(_make_png_bytes((7, 8, 9)))

    # A stand-in for data.db and any other non-photo file in DATA_DIR.
    stray = settings.data_dir / "data.db"
    stray.write_bytes(b"not a photo")

    resp = client.post("/settings/cleanup-photos", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/settings?photos_removed=1"
    assert stray.is_file()
    assert not (settings.data_dir / orphan).exists()


def test_settings_page_shows_cleanup_feedback(client):
    resp = client.get("/settings?photos_removed=3")
    assert resp.status_code == 200
    assert "Removed 3 unused photo file(s)" in resp.text
    assert "Clean up unused photos" in resp.text
