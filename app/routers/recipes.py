import json
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func
from sqlmodel import Session, select

from .. import claude, images
from ..db import get_session
from ..diets import DIET_SLUGS, DIET_TYPES
from ..models import Cookbook, IngredientLine, Recipe, RecipeTag, Tag

router = APIRouter()


class IngredientIn(BaseModel):
    quantity: float | None = None
    unit: str | None = None
    name: str
    note: str | None = None


class DietIn(BaseModel):
    diet: str
    modified: bool = False


class RecipeIn(BaseModel):
    title: str
    servings: int | None = None
    page_number: int | None = None
    cook_time_minutes: int | None = None
    cookbook_id: int | None = None
    notes: str | None = None
    cooked: bool = False
    tags: list[str] = []
    ingredients: list[IngredientIn] = []
    steps: list[str] = []
    source_photos: list[str] = []
    thumbnail: str | None = None
    overall_rating: int | None = None
    taste_rating: int | None = None
    effort_rating: int | None = None
    diets: list[DietIn] = []


class RecipeRatingsIn(BaseModel):
    overall_rating: int | None = Field(default=None, ge=1, le=5)
    taste_rating: int | None = Field(default=None, ge=1, le=5)
    effort_rating: int | None = Field(default=None, ge=1, le=5)


class RecipeCookedIn(BaseModel):
    cooked: bool


class CropRequest(BaseModel):
    source_path: str
    box: tuple[int, int, int, int]
    angle: int = 0
    target: Literal["cookbook_cover", "recipe_thumbnail"]
    target_id: int | None = None


def _gc_unreferenced_tags(session: Session) -> None:
    referenced = select(RecipeTag.tag_id).distinct()
    session.exec(delete(Tag).where(Tag.id.not_in(referenced)))


def _sync_tags(session: Session, recipe_id: int, tag_names: list[str]) -> None:
    session.exec(delete(RecipeTag).where(RecipeTag.recipe_id == recipe_id))
    seen: set[str] = set()
    for raw in tag_names:
        name = raw.strip().lower()
        if not name or name in seen:
            continue
        seen.add(name)
        tag = session.exec(select(Tag).where(Tag.name == name)).first()
        if tag is None:
            tag = Tag(name=name)
            session.add(tag)
            session.flush()
        session.add(RecipeTag(recipe_id=recipe_id, tag_id=tag.id))
    session.flush()
    _gc_unreferenced_tags(session)


def _clean_diets(diets: list[DietIn]) -> list[dict]:
    seen: set[str] = set()
    cleaned = []
    for d in diets:
        if d.diet not in DIET_SLUGS or d.diet in seen:
            continue
        seen.add(d.diet)
        cleaned.append({"diet": d.diet, "modified": d.modified})
    return cleaned


def _valid_cookbook_id(session: Session, cookbook_id: int | None) -> int | None:
    if cookbook_id is None:
        return None
    return cookbook_id if session.get(Cookbook, cookbook_id) is not None else None


def _next_manual_position(session: Session, cookbook_id: int | None) -> int:
    current_max = session.exec(
        select(func.max(Recipe.manual_position)).where(Recipe.cookbook_id == cookbook_id)
    ).first()
    return (current_max or 0) + 1


def _load_recipe_parts(session: Session, recipe_id: int):
    ingredient_lines = session.exec(
        select(IngredientLine)
        .where(IngredientLine.recipe_id == recipe_id)
        .order_by(IngredientLine.position)
    ).all()
    tag_names = session.exec(
        select(Tag.name)
        .join(RecipeTag, RecipeTag.tag_id == Tag.id)
        .where(RecipeTag.recipe_id == recipe_id)
    ).all()
    return ingredient_lines, tag_names


def _parse_optional_int(value: str | None) -> int | None:
    # Query params come from a shared <form> where every field submits, including ones
    # the user never touched -- FastAPI's int | None only defaults to None when the param
    # is *absent*, not when it's present-but-empty ("rating_value=" from an untouched
    # number input), so that has to be handled by hand here.
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


RECIPE_SORT_OPTIONS = [
    ("title", "Title"),
    ("rating", "Rating"),
    ("cook_time", "Cook time"),
    ("effort", "Effort"),
]
RECIPE_SORT_VALUES = {value for value, _ in RECIPE_SORT_OPTIONS}
RECIPE_SORT_COLUMNS = {
    "title": Recipe.title,
    "rating": Recipe.overall_rating,
    "cook_time": Recipe.cook_time_minutes,
    "effort": Recipe.effort_rating,
}
# Sensible default direction per field when the user hasn't picked one explicitly
# (e.g. "highest rated" first, but "quickest"/"easiest" first).
DEFAULT_SORT_DIRECTION = {"title": "asc", "rating": "desc", "cook_time": "asc", "effort": "asc"}


def _apply_recipe_sort(query, sort: str, direction: str):
    column = RECIPE_SORT_COLUMNS.get(sort, Recipe.title)
    ordered = column.desc() if direction == "desc" else column.asc()
    if sort == "title":
        return query.order_by(ordered)
    return query.order_by(column.is_(None), ordered)


@router.get("/scan")
def scan_page(
    request: Request,
    cookbook_id: int | None = None,
    session: Session = Depends(get_session),
):
    cookbooks = session.exec(select(Cookbook).order_by(Cookbook.title)).all()
    return request.app.state.templates.TemplateResponse(
        request,
        "scan.html",
        {
            "cookbooks": cookbooks,
            "default_cookbook_id": _valid_cookbook_id(session, cookbook_id),
            "diet_types": DIET_TYPES,
        },
    )


@router.get("/recipes/new")
def new_recipe_form(
    request: Request,
    cookbook_id: int | None = None,
    session: Session = Depends(get_session),
):
    cookbooks = session.exec(select(Cookbook).order_by(Cookbook.title)).all()
    initial = {"cookbook_id": _valid_cookbook_id(session, cookbook_id)}
    return request.app.state.templates.TemplateResponse(
        request,
        "recipe_form.html",
        {
            "cookbooks": cookbooks,
            "recipe": None,
            "initial_json": json.dumps(initial),
            "diet_types": DIET_TYPES,
        },
    )


@router.get("/recipes")
def list_recipes(
    request: Request,
    q: str | None = None,
    ingredient: str | None = None,
    tag: str | None = None,
    diet: Annotated[list[str], Query()] = [],
    cookbook: str | None = None,
    rating_min: str | None = None,
    cook_time_min: str | None = None,
    cook_time_max: str | None = None,
    effort_min: str | None = None,
    effort_max: str | None = None,
    cooked: str | None = None,
    sort: str = "title",
    direction: str | None = None,
    session: Session = Depends(get_session),
):
    cookbook = _parse_optional_int(cookbook)
    rating_min = _parse_optional_int(rating_min)
    cook_time_min = _parse_optional_int(cook_time_min)
    cook_time_max = _parse_optional_int(cook_time_max)
    effort_min = _parse_optional_int(effort_min)
    effort_max = _parse_optional_int(effort_max)
    # cooked filter: "" (untouched, from the shared form) means no filter; "1"/"0" select
    # cooked/not-cooked respectively.
    cooked_filter = {"1": True, "0": False}.get(cooked)
    selected_diets = [d for d in diet if d in DIET_SLUGS]

    if sort not in RECIPE_SORT_VALUES:
        sort = "title"
    default_direction = DEFAULT_SORT_DIRECTION.get(sort, "asc")
    if direction not in ("asc", "desc"):
        direction = default_direction

    query = select(Recipe)
    if cookbook is not None:
        query = query.where(Recipe.cookbook_id == cookbook)
    if q:
        query = query.where(func.lower(Recipe.title).like(f"%{q.lower()}%"))
    if ingredient:
        query = query.join(
            IngredientLine, IngredientLine.recipe_id == Recipe.id
        ).where(func.lower(IngredientLine.name).like(f"%{ingredient.lower()}%"))
    if tag:
        query = (
            query.join(RecipeTag, RecipeTag.recipe_id == Recipe.id)
            .join(Tag, Tag.id == RecipeTag.tag_id)
            .where(func.lower(Tag.name) == tag.lower())
        )
    if rating_min is not None:
        query = query.where(Recipe.overall_rating >= rating_min)
    if cook_time_min is not None:
        query = query.where(Recipe.cook_time_minutes >= cook_time_min)
    if cook_time_max is not None:
        query = query.where(Recipe.cook_time_minutes <= cook_time_max)
    if effort_min is not None:
        query = query.where(Recipe.effort_rating >= effort_min)
    if effort_max is not None:
        query = query.where(Recipe.effort_rating <= effort_max)
    if cooked_filter is not None:
        query = query.where(Recipe.cooked == cooked_filter)
    query = _apply_recipe_sort(query.distinct(), sort, direction)
    recipes = session.exec(query).all()
    if selected_diets:
        recipes = [
            r for r in recipes if any(d.get("diet") in selected_diets for d in r.diets)
        ]

    all_tags = session.exec(select(Tag).order_by(Tag.name)).all()

    base_params = []
    if q:
        base_params.append(("q", q))
    if ingredient:
        base_params.append(("ingredient", ingredient))
    if cookbook is not None:
        base_params.append(("cookbook", cookbook))
    if rating_min is not None:
        base_params.append(("rating_min", rating_min))
    if cook_time_min is not None:
        base_params.append(("cook_time_min", cook_time_min))
    if cook_time_max is not None:
        base_params.append(("cook_time_max", cook_time_max))
    if effort_min is not None:
        base_params.append(("effort_min", effort_min))
    if effort_max is not None:
        base_params.append(("effort_max", effort_max))
    if cooked_filter is not None:
        base_params.append(("cooked", cooked))
    for d in selected_diets:
        base_params.append(("diet", d))
    if sort != "title":
        base_params.append(("sort", sort))
    if direction != default_direction:
        base_params.append(("direction", direction))
    # tag is the only remaining chip-link filter (everything else lives inside the one
    # form now) -- this preserves every other active filter when building/clearing a tag
    # chip's href.
    query_without_tag = urlencode(base_params)

    return request.app.state.templates.TemplateResponse(
        request,
        "recipes_list.html",
        {
            "recipes": recipes,
            "all_tags": all_tags,
            "diet_types": DIET_TYPES,
            "sort_options": RECIPE_SORT_OPTIONS,
            "q": q or "",
            "ingredient": ingredient or "",
            "tag": tag or "",
            "diet": selected_diets,
            "sort": sort,
            "direction": direction,
            "rating_min": rating_min,
            "cook_time_min": cook_time_min,
            "cook_time_max": cook_time_max,
            "effort_min": effort_min,
            "effort_max": effort_max,
            "cooked": cooked if cooked_filter is not None else "",
            "query_without_tag": query_without_tag,
        },
    )


@router.get("/recipes/{recipe_id}")
def recipe_detail(
    recipe_id: int, request: Request, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)
    cookbook = session.get(Cookbook, recipe.cookbook_id) if recipe.cookbook_id else None
    ingredient_lines, tag_names = _load_recipe_parts(session, recipe_id)
    return request.app.state.templates.TemplateResponse(
        request,
        "recipe_detail.html",
        {
            "recipe": recipe,
            "cookbook": cookbook,
            "ingredient_lines": ingredient_lines,
            "tags": list(tag_names),
        },
    )


@router.get("/recipes/{recipe_id}/cook")
def cooking_mode(
    recipe_id: int, request: Request, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)
    ingredient_lines, _ = _load_recipe_parts(session, recipe_id)
    return request.app.state.templates.TemplateResponse(
        request,
        "cooking_mode.html",
        {"recipe": recipe, "ingredient_lines": ingredient_lines},
    )


@router.get("/recipes/{recipe_id}/edit")
def edit_recipe_form(
    recipe_id: int, request: Request, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)
    cookbooks = session.exec(select(Cookbook).order_by(Cookbook.title)).all()
    ingredient_lines, tag_names = _load_recipe_parts(session, recipe_id)
    initial = {
        "id": recipe.id,
        "title": recipe.title,
        "servings": recipe.servings,
        "page_number": recipe.page_number,
        "cook_time_minutes": recipe.cook_time_minutes,
        "cookbook_id": recipe.cookbook_id,
        "notes": recipe.notes,
        "cooked": recipe.cooked,
        "tags": list(tag_names),
        "ingredients": [
            {"quantity": i.quantity, "unit": i.unit, "name": i.name, "note": i.note}
            for i in ingredient_lines
        ],
        "steps": recipe.steps,
        "source_photos": recipe.source_photos,
        "thumbnail": recipe.thumbnail,
        "overall_rating": recipe.overall_rating,
        "taste_rating": recipe.taste_rating,
        "effort_rating": recipe.effort_rating,
        "diets": recipe.diets,
    }
    return request.app.state.templates.TemplateResponse(
        request,
        "recipe_form.html",
        {
            "cookbooks": cookbooks,
            "recipe": recipe,
            "initial_json": json.dumps(initial),
            "diet_types": DIET_TYPES,
        },
    )


@router.post("/api/scan")
async def scan(photos: list[UploadFile] = File(...), session: Session = Depends(get_session)):
    source_photos = []
    prepared_images = []
    for photo in photos:
        data = await photo.read()
        try:
            source_photos.append(await run_in_threadpool(images.save_upload, data))
            prepared_images.append(await run_in_threadpool(images.prepare_for_api, data))
        except ValueError as e:
            return JSONResponse(status_code=400, content={"detail": str(e)})

    tag_names = list(session.exec(select(Tag.name)).all())
    try:
        parsed = await run_in_threadpool(claude.scan_photos, prepared_images, tag_names)
    except claude.ScanError as e:
        return JSONResponse(
            status_code=502,
            content={"detail": str(e), "source_photos": source_photos},
        )

    return {"parsed": parsed.model_dump(), "source_photos": source_photos}


@router.post("/api/recipes")
def create_recipe(payload: RecipeIn, session: Session = Depends(get_session)):
    recipe = Recipe(
        title=payload.title,
        servings=payload.servings,
        page_number=payload.page_number,
        cook_time_minutes=payload.cook_time_minutes,
        cookbook_id=payload.cookbook_id,
        notes=payload.notes,
        cooked=payload.cooked,
        steps=payload.steps,
        source_photos=payload.source_photos,
        thumbnail=payload.thumbnail,
        overall_rating=payload.overall_rating,
        taste_rating=payload.taste_rating,
        effort_rating=payload.effort_rating,
        diets=_clean_diets(payload.diets),
        manual_position=_next_manual_position(session, payload.cookbook_id),
    )
    session.add(recipe)
    session.flush()

    for position, ingredient in enumerate(payload.ingredients):
        session.add(
            IngredientLine(
                recipe_id=recipe.id,
                position=position,
                quantity=ingredient.quantity,
                unit=ingredient.unit,
                name=ingredient.name,
                note=ingredient.note,
            )
        )
    _sync_tags(session, recipe.id, payload.tags)
    session.commit()
    return {"id": recipe.id}


@router.put("/api/recipes/{recipe_id}")
def update_recipe(
    recipe_id: int, payload: RecipeIn, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)

    recipe.title = payload.title
    recipe.servings = payload.servings
    recipe.page_number = payload.page_number
    recipe.cook_time_minutes = payload.cook_time_minutes
    if payload.cookbook_id != recipe.cookbook_id:
        recipe.manual_position = _next_manual_position(session, payload.cookbook_id)
    recipe.cookbook_id = payload.cookbook_id
    recipe.notes = payload.notes
    recipe.cooked = payload.cooked
    recipe.steps = payload.steps
    recipe.source_photos = payload.source_photos
    recipe.thumbnail = payload.thumbnail
    recipe.overall_rating = payload.overall_rating
    recipe.taste_rating = payload.taste_rating
    recipe.effort_rating = payload.effort_rating
    recipe.diets = _clean_diets(payload.diets)
    session.add(recipe)

    session.exec(delete(IngredientLine).where(IngredientLine.recipe_id == recipe_id))
    for position, ingredient in enumerate(payload.ingredients):
        session.add(
            IngredientLine(
                recipe_id=recipe_id,
                position=position,
                quantity=ingredient.quantity,
                unit=ingredient.unit,
                name=ingredient.name,
                note=ingredient.note,
            )
        )
    _sync_tags(session, recipe_id, payload.tags)
    session.commit()
    return {"id": recipe.id}


@router.patch("/api/recipes/{recipe_id}/ratings")
def update_recipe_ratings(
    recipe_id: int, payload: RecipeRatingsIn, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)

    recipe.overall_rating = payload.overall_rating
    recipe.taste_rating = payload.taste_rating
    recipe.effort_rating = payload.effort_rating
    session.add(recipe)
    session.commit()
    return {
        "id": recipe.id,
        "overall_rating": recipe.overall_rating,
        "taste_rating": recipe.taste_rating,
        "effort_rating": recipe.effort_rating,
    }


@router.patch("/api/recipes/{recipe_id}/cooked")
def update_recipe_cooked(
    recipe_id: int, payload: RecipeCookedIn, session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)

    recipe.cooked = payload.cooked
    session.add(recipe)
    session.commit()
    return {"id": recipe.id, "cooked": recipe.cooked}


@router.post("/api/photos/upload")
async def upload_photo(photo: UploadFile = File(...)):
    data = await photo.read()
    try:
        path = await run_in_threadpool(images.save_upload, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"path": path}


@router.post("/api/photos/crop")
def crop_photo(payload: CropRequest, session: Session = Depends(get_session)):
    try:
        new_path = images.crop_and_rotate(payload.source_path, payload.box, payload.angle)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if payload.target_id is not None:
        if payload.target == "cookbook_cover":
            cookbook = session.get(Cookbook, payload.target_id)
            if cookbook is None:
                raise HTTPException(status_code=404)
            cookbook.cover_image = new_path
            session.add(cookbook)
        else:
            recipe = session.get(Recipe, payload.target_id)
            if recipe is None:
                raise HTTPException(status_code=404)
            recipe.thumbnail = new_path
            session.add(recipe)
        session.commit()

    return {"path": new_path}


@router.post("/recipes/{recipe_id}/delete")
def delete_recipe(recipe_id: int, session: Session = Depends(get_session)):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)
    session.exec(delete(IngredientLine).where(IngredientLine.recipe_id == recipe_id))
    session.exec(delete(RecipeTag).where(RecipeTag.recipe_id == recipe_id))
    session.delete(recipe)
    session.flush()
    _gc_unreferenced_tags(session)
    session.commit()
    return RedirectResponse(url="/", status_code=303)


@router.post("/recipes/{recipe_id}/move")
def move_recipe(
    recipe_id: int, direction: str = Form(...), session: Session = Depends(get_session)
):
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404)

    siblings = session.exec(
        select(Recipe)
        .where(Recipe.cookbook_id == recipe.cookbook_id)
        .order_by(Recipe.manual_position.is_(None), Recipe.manual_position, Recipe.id)
    ).all()
    idx = next((i for i, r in enumerate(siblings) if r.id == recipe_id), None)
    if idx is not None:
        swap_idx = idx - 1 if direction == "up" else idx + 1 if direction == "down" else idx
        if 0 <= swap_idx < len(siblings) and swap_idx != idx:
            other = siblings[swap_idx]
            recipe.manual_position, other.manual_position = (
                other.manual_position,
                recipe.manual_position,
            )
            session.add(recipe)
            session.add(other)
            session.commit()

    redirect_target = f"/cookbooks/{recipe.cookbook_id}" if recipe.cookbook_id else "/unfiled"
    return RedirectResponse(url=f"{redirect_target}?sort=manual", status_code=303)
