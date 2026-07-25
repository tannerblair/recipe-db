import io
import json
import zipfile

from PIL import Image
from sqlmodel import Session, select

from app import export
from app.config import settings
from app.db import build_engine, create_all
from app.models import Cookbook, IngredientLine, Recipe, RecipeTag, Tag


def _make_png_bytes(color=(0, 128, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), color).save(buf, format="PNG")
    return buf.getvalue()


def _seed_full_recipe(session: Session, *, title="Tomato Soup", cookbook_title="Soups Book"):
    cookbook = Cookbook(title=cookbook_title, author="Some Author")
    session.add(cookbook)
    session.commit()
    session.refresh(cookbook)

    from app import images

    cover_path = images.save_upload(_make_png_bytes((10, 20, 30)))
    cookbook.cover_image = cover_path
    session.add(cookbook)

    thumb_path = images.save_upload(_make_png_bytes((40, 50, 60)))
    source_path = images.save_upload(_make_png_bytes((70, 80, 90)))

    recipe = Recipe(
        cookbook_id=cookbook.id,
        title=title,
        servings=4,
        cook_time_minutes=25,
        overall_rating=5,
        taste_rating=4,
        effort_rating=2,
        thumbnail=thumb_path,
        manual_position=3,
        diets=[{"diet": "vegetarian", "modified": False}],
        steps=["Simmer.", "Blend."],
        source_photos=[source_path],
        notes="Great with bread.",
        cooked=True,
    )
    session.add(recipe)
    session.commit()
    session.refresh(recipe)

    session.add(
        IngredientLine(recipe_id=recipe.id, position=0, quantity=2.0, unit="cup", name="tomato")
    )
    session.add(
        IngredientLine(recipe_id=recipe.id, position=1, quantity=None, unit=None, name="salt")
    )

    tag = session.exec(select(Tag).where(Tag.name == "soup")).first()
    if tag is None:
        tag = Tag(name="soup")
        session.add(tag)
        session.commit()
        session.refresh(tag)
    session.add(RecipeTag(recipe_id=recipe.id, tag_id=tag.id))
    session.commit()

    return cookbook, recipe


def test_export_produces_zip_with_data_json_and_photos(session):
    cookbook, recipe = _seed_full_recipe(session)

    archive_bytes = export.build_export(session)

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        names = zf.namelist()
        assert "data.json" in names
        assert cookbook.cover_image in names
        assert recipe.thumbnail in names
        assert recipe.source_photos[0] in names

        data = json.loads(zf.read("data.json"))
        assert data["cookbooks"][0]["title"] == "Soups Book"
        assert data["recipes"][0]["title"] == "Tomato Soup"
        assert data["recipes"][0]["overall_rating"] == 5
        assert len(data["ingredient_lines"]) == 2
        assert data["tags"][0]["name"] == "soup"


def test_round_trip_export_import_into_fresh_db_reproduces_data(session, tmp_path_factory):
    _seed_full_recipe(session)
    archive_bytes = export.build_export(session)

    # Simulate a second, completely empty server.
    server_b_dir = tmp_path_factory.mktemp("server-b")
    original_data_dir = settings.data_dir
    settings.data_dir = server_b_dir
    try:
        engine_b = build_engine(None)
        create_all(engine_b)
        with Session(engine_b) as session_b:
            summary = export.apply_import(session_b, archive_bytes)
            assert summary.cookbooks_created == 1
            assert summary.tags_created == 1
            assert summary.recipes_created == 1
            assert summary.recipes_skipped == 0

            cookbook_b = session_b.exec(select(Cookbook)).one()
            assert cookbook_b.title == "Soups Book"
            assert cookbook_b.cover_image is not None
            assert (server_b_dir / cookbook_b.cover_image).is_file()

            recipe_b = session_b.exec(select(Recipe)).one()
            assert recipe_b.title == "Tomato Soup"
            assert recipe_b.cookbook_id == cookbook_b.id
            assert recipe_b.overall_rating == 5
            assert recipe_b.cook_time_minutes == 25
            assert recipe_b.manual_position == 3
            assert recipe_b.diets == [{"diet": "vegetarian", "modified": False}]
            assert recipe_b.cooked is True
            assert (server_b_dir / recipe_b.thumbnail).is_file()
            assert (server_b_dir / recipe_b.source_photos[0]).is_file()

            lines_b = session_b.exec(
                select(IngredientLine).where(IngredientLine.recipe_id == recipe_b.id)
            ).all()
            assert {line.name for line in lines_b} == {"tomato", "salt"}

            tag_b = session_b.exec(select(Tag)).one()
            assert tag_b.name == "soup"
    finally:
        settings.data_dir = original_data_dir


def test_import_skips_existing_recipe_but_adds_new_one(session):
    cookbook, existing_recipe = _seed_full_recipe(session, title="Tomato Soup")

    # Build an export representing ANOTHER server with the same cookbook/recipe
    # (should be recognized as a duplicate) plus one genuinely new recipe.
    other_engine = build_engine(None)
    create_all(other_engine)
    with Session(other_engine) as other_session:
        _seed_full_recipe(other_session, title="Tomato Soup", cookbook_title="Soups Book")
        _seed_full_recipe(other_session, title="Chicken Soup", cookbook_title="Soups Book")
        archive_bytes = export.build_export(other_session)

    summary = export.apply_import(session, archive_bytes)

    assert summary.cookbooks_created == 0  # "Soups Book" already exists, reused
    assert summary.recipes_created == 1  # only "Chicken Soup" is new
    assert summary.recipes_skipped == 1  # "Tomato Soup" already exists

    titles = session.exec(select(Recipe.title)).all()
    assert sorted(titles) == ["Chicken Soup", "Tomato Soup"]


def test_import_dry_run_does_not_write_anything(session):
    _seed_full_recipe(session)
    archive_bytes = export.build_export(session)

    other_engine = build_engine(None)
    create_all(other_engine)
    with Session(other_engine) as other_session:
        photo_count_before = len(list(settings.data_dir.glob("photos/*")))

        summary = export.preview_import(other_session, archive_bytes)

        assert summary.cookbooks_created == 1
        assert summary.recipes_created == 1
        assert other_session.exec(select(Cookbook)).all() == []
        assert other_session.exec(select(Recipe)).all() == []

        photo_count_after = len(list(settings.data_dir.glob("photos/*")))
        assert photo_count_after == photo_count_before


def test_import_route_invalid_archive_400(client):
    files = {"archive": ("bad.zip", b"not a zip file", "application/zip")}
    resp = client.post("/api/import", files=files, data={"dry_run": "false"})
    assert resp.status_code == 400


def test_export_route_returns_zip(client, session):
    _seed_full_recipe(session)
    resp = client.get("/api/export")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        assert "data.json" in zf.namelist()


def test_settings_page_renders(client):
    resp = client.get("/settings")
    assert resp.status_code == 200
    assert "Export" in resp.text
    assert "Import" in resp.text


def test_export_recipe_dict_covers_every_recipe_column(session):
    """Guard against a future Recipe column silently being dropped from export,
    the way `diets` and `manual_position` previously were."""
    _seed_full_recipe(session)
    archive_bytes = export.build_export(session)

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        data = json.loads(zf.read("data.json"))

    exported_keys = set(data["recipes"][0].keys())

    # `created_at` is deliberately not exported: it's regenerated for the new
    # row on import rather than round-tripped.
    deliberately_excluded = {"created_at"}
    expected_keys = set(Recipe.model_fields.keys()) - deliberately_excluded

    assert exported_keys == expected_keys
