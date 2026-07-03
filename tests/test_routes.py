import io

from PIL import Image
from sqlmodel import Session

from app.models import Cookbook, Recipe


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (0, 128, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_bookshelf_empty(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "No cookbooks yet" in resp.text


def test_create_cookbook_without_cover(client):
    resp = client.post(
        "/cookbooks/new",
        data={"title": "Joy of Cooking", "author": "Irma Rombauer"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    location = resp.headers["location"]
    assert location.startswith("/cookbooks/")

    detail = client.get(location)
    assert detail.status_code == 200
    assert "Joy of Cooking" in detail.text
    assert "Irma Rombauer" in detail.text


def test_create_cookbook_with_cover(client):
    files = {"cover": ("cover.png", _make_png_bytes(), "image/png")}
    resp = client.post(
        "/cookbooks/new",
        data={"title": "Salt Fat Acid Heat", "author": "Samin Nosrat"},
        files=files,
        follow_redirects=False,
    )
    assert resp.status_code == 303

    detail = client.get(resp.headers["location"])
    assert detail.status_code == 200
    assert "Salt Fat Acid Heat" in detail.text
    assert "/photos/" in detail.text

    photo_url = detail.text.split('src="')[1].split('"')[0]
    photo_resp = client.get(photo_url)
    assert photo_resp.status_code == 200
    assert photo_resp.headers["content-type"] == "image/jpeg"


def test_create_cookbook_rejects_invalid_cover(client):
    files = {"cover": ("cover.png", b"not an image", "image/png")}
    resp = client.post(
        "/cookbooks/new",
        data={"title": "Bad Cover Book"},
        files=files,
    )
    assert resp.status_code == 400


def test_bookshelf_shows_unfiled_only_when_recipes_exist(client, session):
    resp = client.get("/")
    assert "Unfiled" not in resp.text

    recipe = Recipe(cookbook_id=None, title="Loose clipping", steps=[], source_photos=[])
    session.add(recipe)
    session.commit()

    resp = client.get("/")
    assert "Unfiled" in resp.text

    unfiled_page = client.get("/unfiled")
    assert unfiled_page.status_code == 200
    assert "Loose clipping" in unfiled_page.text


def test_edit_cookbook(client, session):
    cookbook = Cookbook(title="Old Title")
    session.add(cookbook)
    session.commit()
    session.refresh(cookbook)

    resp = client.post(
        f"/cookbooks/{cookbook.id}/edit",
        data={"title": "New Title", "author": "New Author"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    detail = client.get(f"/cookbooks/{cookbook.id}")
    assert "New Title" in detail.text
    assert "New Author" in detail.text


def test_delete_cookbook_unfiles_recipes(client, session, engine):
    cookbook = Cookbook(title="Temp Book")
    session.add(cookbook)
    session.commit()
    session.refresh(cookbook)
    cookbook_id = cookbook.id

    recipe = Recipe(cookbook_id=cookbook.id, title="Soup", steps=[], source_photos=[])
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    recipe_id = recipe.id

    resp = client.post(f"/cookbooks/{cookbook_id}/delete", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"

    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cookbook_id is None
        assert verify_session.get(Cookbook, cookbook_id) is None


def test_cookbook_detail_404(client):
    resp = client.get("/cookbooks/999")
    assert resp.status_code == 404
