import re

from sqlalchemy import delete
from sqlmodel import Session, select

from .models import IngredientLine, ShoppingListItem
from .units import format_quantity, normalize_unit

_MANUAL_ITEM_RE = re.compile(
    r"^\s*(?P<qty>\d+(?:\.\d+)?(?:/\d+)?)\s+(?:(?P<unit>[a-zA-Z]+\.?)\s+)?(?P<rest>.+)$"
)


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _parse_number(qty_str: str) -> float:
    if "/" in qty_str:
        numerator, denominator = qty_str.split("/")
        return float(numerator) / float(denominator)
    return float(qty_str)


def parse_manual_item(text: str) -> tuple[float | None, str | None, str]:
    """Leniently parse a manual shopping-list entry into (quantity, unit, name)."""
    text = text.strip()
    match = _MANUAL_ITEM_RE.match(text)
    if not match:
        return None, None, text

    quantity = _parse_number(match.group("qty"))
    unit_candidate = match.group("unit")
    rest = match.group("rest").strip()

    if unit_candidate and normalize_unit(unit_candidate) is not None:
        return quantity, unit_candidate, rest

    name = f"{unit_candidate} {rest}".strip() if unit_candidate else rest
    return quantity, None, name


def _try_merge(
    existing: ShoppingListItem,
    new_quantity: float,
    new_unit: str | None,
) -> tuple[float, str | None] | None:
    if existing.quantity is None:
        return None

    existing_norm = normalize_unit(existing.unit)
    new_norm = normalize_unit(new_unit)

    if existing_norm is not None and new_norm is not None:
        if existing_norm[1] != new_norm[1]:
            return None
        existing_base = existing.quantity * existing_norm[2]
        new_base = new_quantity * new_norm[2]
        total = existing_base + new_base
        if existing_norm[2] >= new_norm[2]:
            larger_unit, larger_factor = existing_norm[0], existing_norm[2]
        else:
            larger_unit, larger_factor = new_norm[0], new_norm[2]
        return total / larger_factor, larger_unit

    if existing_norm is None and new_norm is None:
        existing_key = (existing.unit or "").strip().lower()
        new_key = (new_unit or "").strip().lower()
        if existing_key == new_key:
            return existing.quantity + new_quantity, existing.unit
        return None

    return None


def _add_item(
    session: Session, name: str, quantity: float | None, unit: str | None, source: str
) -> None:
    normalized_name = _normalize_name(name)

    if quantity is not None:
        candidates = session.exec(
            select(ShoppingListItem)
            .where(ShoppingListItem.normalized_name == normalized_name)
            .where(ShoppingListItem.checked.is_(False))
            .where(ShoppingListItem.quantity.is_not(None))
        ).all()
        for existing in candidates:
            merged = _try_merge(existing, quantity, unit)
            if merged is not None:
                existing.quantity, existing.unit = merged
                session.add(existing)
                return

    session.add(
        ShoppingListItem(
            name=name.strip(),
            normalized_name=normalized_name,
            quantity=quantity,
            unit=unit,
            checked=False,
            source=source,
        )
    )


def add_recipe_to_list(session: Session, recipe_id: int, multiplier: float) -> None:
    lines = session.exec(
        select(IngredientLine)
        .where(IngredientLine.recipe_id == recipe_id)
        .order_by(IngredientLine.position)
    ).all()
    for line in lines:
        quantity = line.quantity * multiplier if line.quantity is not None else None
        _add_item(session, line.name, quantity, line.unit, source="recipe")
    session.commit()


def add_manual_item(
    session: Session, name: str, quantity: float | None, unit: str | None
) -> None:
    _add_item(session, name, quantity, unit, source="manual")
    session.commit()


def clear_checked(session: Session) -> None:
    session.exec(delete(ShoppingListItem).where(ShoppingListItem.checked.is_(True)))
    session.commit()


def clear_all(session: Session) -> None:
    session.exec(delete(ShoppingListItem))
    session.commit()


def export_text(session: Session) -> str:
    items = session.exec(
        select(ShoppingListItem)
        .where(ShoppingListItem.checked.is_(False))
        .order_by(ShoppingListItem.name)
    ).all()
    lines = []
    for item in items:
        if item.quantity is not None:
            qty_str = format_quantity(item.quantity, item.unit)
            unit_str = f" {item.unit}" if item.unit else ""
            lines.append(f"{item.name} — {qty_str}{unit_str}")
        else:
            lines.append(item.name)
    return "\n".join(lines)
