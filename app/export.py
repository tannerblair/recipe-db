import io
import json
import zipfile
from dataclasses import dataclass

from sqlmodel import Session, select

from . import images
from .models import Cookbook, IngredientLine, Recipe, RecipeTag, Tag

EXPORT_VERSION = 1
DATA_FILENAME = "data.json"


def referenced_photo_paths(session: Session) -> set[str]:
    """Every relative photo path referenced by the database: cookbook covers,
    recipe thumbnails, and recipe source photos."""
    photo_paths: set[str] = set()
    for cb in session.exec(select(Cookbook)).all():
        if cb.cover_image:
            photo_paths.add(cb.cover_image)
    for r in session.exec(select(Recipe)).all():
        if r.thumbnail:
            photo_paths.add(r.thumbnail)
        photo_paths.update(r.source_photos)
    return photo_paths


def build_export(session: Session) -> bytes:
    """A zip archive: data.json (every Cookbook/Recipe/IngredientLine/Tag/RecipeTag --
    ShoppingListItem is excluded, it's ephemeral/server-local) plus every referenced
    photo file under its original relative path."""
    cookbooks = session.exec(select(Cookbook)).all()
    recipes = session.exec(select(Recipe)).all()
    ingredient_lines = session.exec(select(IngredientLine)).all()
    tags = session.exec(select(Tag)).all()
    recipe_tags = session.exec(select(RecipeTag)).all()

    data = {
        "version": EXPORT_VERSION,
        "cookbooks": [
            {"id": cb.id, "title": cb.title, "author": cb.author, "cover_image": cb.cover_image}
            for cb in cookbooks
        ],
        "recipes": [
            {
                "id": r.id,
                "cookbook_id": r.cookbook_id,
                "title": r.title,
                "servings": r.servings,
                "page_number": r.page_number,
                "cook_time_minutes": r.cook_time_minutes,
                "overall_rating": r.overall_rating,
                "taste_rating": r.taste_rating,
                "effort_rating": r.effort_rating,
                "thumbnail": r.thumbnail,
                "manual_position": r.manual_position,
                "diets": r.diets,
                "steps": r.steps,
                "source_photos": r.source_photos,
                "notes": r.notes,
                "cooked": r.cooked,
            }
            for r in recipes
        ],
        "ingredient_lines": [
            {
                "recipe_id": i.recipe_id,
                "position": i.position,
                "quantity": i.quantity,
                "unit": i.unit,
                "name": i.name,
                "note": i.note,
            }
            for i in ingredient_lines
        ],
        "tags": [{"id": t.id, "name": t.name} for t in tags],
        "recipe_tags": [{"recipe_id": rt.recipe_id, "tag_id": rt.tag_id} for rt in recipe_tags],
    }

    photo_paths = referenced_photo_paths(session)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(DATA_FILENAME, json.dumps(data, indent=2))
        for relative_path in photo_paths:
            try:
                abs_path = images.resolve_photo_path(relative_path)
            except ValueError:
                continue
            if abs_path.is_file():
                zf.write(abs_path, arcname=relative_path)

    return buffer.getvalue()


@dataclass
class ImportSummary:
    cookbooks_created: int
    tags_created: int
    recipes_created: int
    recipes_skipped: int


def _extract_and_save_photo(zf: zipfile.ZipFile, relative_path: str) -> str | None:
    try:
        data = zf.read(relative_path)
    except KeyError:
        return None
    try:
        return images.save_upload(data)
    except ValueError:
        return None


def _run_import(session: Session, archive_bytes: bytes, *, dry_run: bool) -> ImportSummary:
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        data = json.loads(zf.read(DATA_FILENAME))

        cookbook_id_map: dict[int, int] = {}
        cookbooks_created = 0
        for cb in data.get("cookbooks", []):
            existing = session.exec(
                select(Cookbook).where(Cookbook.title == cb["title"])
            ).first()
            if existing:
                cookbook_id_map[cb["id"]] = existing.id
                continue
            cover_image = None
            if not dry_run and cb.get("cover_image"):
                cover_image = _extract_and_save_photo(zf, cb["cover_image"])
            new_cookbook = Cookbook(
                title=cb["title"], author=cb.get("author"), cover_image=cover_image
            )
            session.add(new_cookbook)
            session.flush()
            cookbook_id_map[cb["id"]] = new_cookbook.id
            cookbooks_created += 1

        tag_id_map: dict[int, int] = {}
        tags_created = 0
        for tag in data.get("tags", []):
            name = tag["name"].strip().lower()
            existing = session.exec(select(Tag).where(Tag.name == name)).first()
            if existing:
                tag_id_map[tag["id"]] = existing.id
                continue
            new_tag = Tag(name=name)
            session.add(new_tag)
            session.flush()
            tag_id_map[tag["id"]] = new_tag.id
            tags_created += 1

        recipe_id_map: dict[int, int] = {}
        recipes_created = 0
        recipes_skipped = 0
        for recipe in data.get("recipes", []):
            raw_cookbook_id = recipe.get("cookbook_id")
            mapped_cookbook_id = (
                cookbook_id_map.get(raw_cookbook_id) if raw_cookbook_id is not None else None
            )
            existing = session.exec(
                select(Recipe)
                .where(Recipe.title == recipe["title"])
                .where(Recipe.cookbook_id == mapped_cookbook_id)
            ).first()
            if existing:
                recipes_skipped += 1
                continue

            thumbnail = None
            source_photos: list[str] = []
            if not dry_run:
                if recipe.get("thumbnail"):
                    thumbnail = _extract_and_save_photo(zf, recipe["thumbnail"])
                source_photos = [
                    saved
                    for saved in (
                        _extract_and_save_photo(zf, p) for p in recipe.get("source_photos", [])
                    )
                    if saved is not None
                ]

            new_recipe = Recipe(
                cookbook_id=mapped_cookbook_id,
                title=recipe["title"],
                servings=recipe.get("servings"),
                page_number=recipe.get("page_number"),
                cook_time_minutes=recipe.get("cook_time_minutes"),
                overall_rating=recipe.get("overall_rating"),
                taste_rating=recipe.get("taste_rating"),
                effort_rating=recipe.get("effort_rating"),
                thumbnail=thumbnail,
                manual_position=recipe.get("manual_position"),
                diets=recipe.get("diets", []),
                steps=recipe.get("steps", []),
                source_photos=source_photos,
                notes=recipe.get("notes"),
                cooked=recipe.get("cooked", False),
            )
            session.add(new_recipe)
            session.flush()
            recipe_id_map[recipe["id"]] = new_recipe.id
            recipes_created += 1

        for line in data.get("ingredient_lines", []):
            new_recipe_id = recipe_id_map.get(line["recipe_id"])
            if new_recipe_id is None:
                continue  # belongs to a recipe that was skipped as a duplicate
            session.add(
                IngredientLine(
                    recipe_id=new_recipe_id,
                    position=line["position"],
                    quantity=line.get("quantity"),
                    unit=line.get("unit"),
                    name=line["name"],
                    note=line.get("note"),
                )
            )

        for rt in data.get("recipe_tags", []):
            new_recipe_id = recipe_id_map.get(rt["recipe_id"])
            new_tag_id = tag_id_map.get(rt["tag_id"])
            if new_recipe_id is None or new_tag_id is None:
                continue
            session.add(RecipeTag(recipe_id=new_recipe_id, tag_id=new_tag_id))

        if dry_run:
            session.rollback()
        else:
            session.commit()

    return ImportSummary(
        cookbooks_created=cookbooks_created,
        tags_created=tags_created,
        recipes_created=recipes_created,
        recipes_skipped=recipes_skipped,
    )


def preview_import(session: Session, archive_bytes: bytes) -> ImportSummary:
    """Dry run: reports what apply_import() would do, without writing anything --
    neither DB rows (rolled back) nor photo files (skipped entirely in this mode)."""
    return _run_import(session, archive_bytes, dry_run=True)


def apply_import(session: Session, archive_bytes: bytes) -> ImportSummary:
    return _run_import(session, archive_bytes, dry_run=False)
