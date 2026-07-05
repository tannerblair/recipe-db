from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlmodel import Session, select

from .. import images
from ..db import get_session
from ..models import Cookbook, Recipe

router = APIRouter()

SORT_OPTIONS = [
    ("page", "Page #"),
    ("created", "Date added"),
    ("rating", "Rating"),
    ("manual", "Manual"),
]
SORT_VALUES = {value for value, _ in SORT_OPTIONS}


def _sorted_recipes(query, sort: str):
    if sort == "rating":
        return query.order_by(Recipe.overall_rating.is_(None), Recipe.overall_rating.desc())
    if sort == "created":
        return query.order_by(Recipe.created_at.desc())
    if sort == "manual":
        return query.order_by(Recipe.manual_position.is_(None), Recipe.manual_position, Recipe.id)
    return query.order_by(Recipe.page_number.is_(None), Recipe.page_number, Recipe.title)


@router.get("/")
def bookshelf(request: Request, session: Session = Depends(get_session)):
    cookbooks = session.exec(select(Cookbook).order_by(Cookbook.title)).all()
    has_unfiled = (
        session.exec(select(Recipe.id).where(Recipe.cookbook_id.is_(None)).limit(1)).first()
        is not None
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "bookshelf.html",
        {"cookbooks": cookbooks, "show_unfiled": has_unfiled},
    )


@router.get("/unfiled")
def unfiled_recipes(
    request: Request, sort: str = "page", session: Session = Depends(get_session)
):
    if sort not in SORT_VALUES:
        sort = "page"
    query = _sorted_recipes(select(Recipe).where(Recipe.cookbook_id.is_(None)), sort)
    recipes = session.exec(query).all()
    return request.app.state.templates.TemplateResponse(
        request,
        "cookbook_detail.html",
        {"cookbook": None, "recipes": recipes, "sort": sort, "sort_options": SORT_OPTIONS},
    )


@router.get("/cookbooks/new")
def new_cookbook_form(request: Request):
    return request.app.state.templates.TemplateResponse(
        request, "cookbook_form.html", {"cookbook": None}
    )


@router.post("/cookbooks/new")
async def create_cookbook(
    title: str = Form(...),
    author: str | None = Form(None),
    cover: UploadFile | None = File(None),
    session: Session = Depends(get_session),
):
    cover_image = None
    if cover is not None and cover.filename:
        data = await cover.read()
        try:
            cover_image = images.save_upload(data)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    cookbook = Cookbook(title=title, author=author or None, cover_image=cover_image)
    session.add(cookbook)
    session.commit()
    session.refresh(cookbook)
    return RedirectResponse(url=f"/cookbooks/{cookbook.id}", status_code=303)


@router.get("/cookbooks/{cookbook_id}")
def cookbook_detail(
    cookbook_id: int,
    request: Request,
    sort: str = "page",
    session: Session = Depends(get_session),
):
    cookbook = session.get(Cookbook, cookbook_id)
    if cookbook is None:
        raise HTTPException(status_code=404)
    if sort not in SORT_VALUES:
        sort = "page"
    query = _sorted_recipes(select(Recipe).where(Recipe.cookbook_id == cookbook_id), sort)
    recipes = session.exec(query).all()
    return request.app.state.templates.TemplateResponse(
        request,
        "cookbook_detail.html",
        {"cookbook": cookbook, "recipes": recipes, "sort": sort, "sort_options": SORT_OPTIONS},
    )


@router.get("/cookbooks/{cookbook_id}/edit")
def edit_cookbook_form(
    cookbook_id: int, request: Request, session: Session = Depends(get_session)
):
    cookbook = session.get(Cookbook, cookbook_id)
    if cookbook is None:
        raise HTTPException(status_code=404)
    return request.app.state.templates.TemplateResponse(
        request, "cookbook_form.html", {"cookbook": cookbook}
    )


@router.post("/cookbooks/{cookbook_id}/edit")
async def update_cookbook(
    cookbook_id: int,
    title: str = Form(...),
    author: str | None = Form(None),
    cover: UploadFile | None = File(None),
    session: Session = Depends(get_session),
):
    cookbook = session.get(Cookbook, cookbook_id)
    if cookbook is None:
        raise HTTPException(status_code=404)

    if cover is not None and cover.filename:
        data = await cover.read()
        try:
            cookbook.cover_image = images.save_upload(data)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    cookbook.title = title
    cookbook.author = author or None
    session.add(cookbook)
    session.commit()
    return RedirectResponse(url=f"/cookbooks/{cookbook_id}", status_code=303)


@router.post("/cookbooks/{cookbook_id}/delete")
def delete_cookbook(cookbook_id: int, session: Session = Depends(get_session)):
    cookbook = session.get(Cookbook, cookbook_id)
    if cookbook is None:
        raise HTTPException(status_code=404)
    recipes = session.exec(select(Recipe).where(Recipe.cookbook_id == cookbook_id)).all()
    for recipe in recipes:
        recipe.cookbook_id = None
        session.add(recipe)
    session.delete(cookbook)
    session.commit()
    return RedirectResponse(url="/", status_code=303)
