from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from .. import shopping
from ..db import get_session
from ..models import ShoppingListItem

router = APIRouter()


class AddToListIn(BaseModel):
    recipe_id: int
    multiplier: float


@router.get("/shopping-list")
def shopping_list_page(request: Request, session: Session = Depends(get_session)):
    items = session.exec(
        select(ShoppingListItem).order_by(ShoppingListItem.checked, ShoppingListItem.name)
    ).all()
    return request.app.state.templates.TemplateResponse(
        request, "shopping.html", {"items": items}
    )


@router.post("/api/shopping-list/add")
def add_to_list(payload: AddToListIn, session: Session = Depends(get_session)):
    shopping.add_recipe_to_list(session, payload.recipe_id, payload.multiplier)
    return {"ok": True}


@router.post("/shopping-list/manual-add")
def manual_add(text: str = Form(...), session: Session = Depends(get_session)):
    quantity, unit, name = shopping.parse_manual_item(text)
    shopping.add_manual_item(session, name, quantity, unit)
    return RedirectResponse(url="/shopping-list", status_code=303)


@router.post("/shopping-list/{item_id}/toggle")
def toggle_item(item_id: int, session: Session = Depends(get_session)):
    item = session.get(ShoppingListItem, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    item.checked = not item.checked
    session.add(item)
    session.commit()
    return RedirectResponse(url="/shopping-list", status_code=303)


@router.post("/shopping-list/clear-checked")
def clear_checked_route(session: Session = Depends(get_session)):
    shopping.clear_checked(session)
    return RedirectResponse(url="/shopping-list", status_code=303)


@router.post("/shopping-list/clear-all")
def clear_all_route(session: Session = Depends(get_session)):
    shopping.clear_all(session)
    return RedirectResponse(url="/shopping-list", status_code=303)


@router.get("/api/shopping-list/text")
def shopping_list_text(session: Session = Depends(get_session)):
    text = shopping.export_text(session)
    return PlainTextResponse(text)
