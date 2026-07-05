import pytest
from sqlmodel import select

from app import shopping
from app.models import IngredientLine, Recipe, ShoppingListItem


def _make_recipe_with_lines(session, *ingredient_specs):
    recipe = Recipe(title="Test Recipe", steps=[], source_photos=[])
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    for position, (name, qty, unit) in enumerate(ingredient_specs):
        session.add(
            IngredientLine(
                recipe_id=recipe.id, position=position, quantity=qty, unit=unit, name=name
            )
        )
    session.commit()
    return recipe.id


# --- merge rule -------------------------------------------------------------


def test_tbsp_and_cup_merge_to_cup(session):
    recipe_id = _make_recipe_with_lines(session, ("flour", 2.0, "tbsp"))
    shopping.add_recipe_to_list(session, recipe_id, 1.0)

    recipe_id2 = _make_recipe_with_lines(session, ("flour", 1.0, "cup"))
    shopping.add_recipe_to_list(session, recipe_id2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 1
    assert rows[0].unit == "cup"
    assert rows[0].quantity == pytest.approx(1.125, abs=1e-3)


def test_g_and_kg_merge_to_kg(session):
    r1 = _make_recipe_with_lines(session, ("sugar", 500.0, "g"))
    shopping.add_recipe_to_list(session, r1, 1.0)
    r2 = _make_recipe_with_lines(session, ("sugar", 1.0, "kg"))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 1
    assert rows[0].unit == "kg"
    assert rows[0].quantity == pytest.approx(1.5)


def test_clove_and_clove_merge(session):
    r1 = _make_recipe_with_lines(session, ("garlic", 2.0, "clove"))
    shopping.add_recipe_to_list(session, r1, 1.0)
    r2 = _make_recipe_with_lines(session, ("garlic", 3.0, "clove"))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 1
    assert rows[0].quantity == 5.0
    assert rows[0].unit == "clove"


def test_clove_and_head_do_not_merge(session):
    r1 = _make_recipe_with_lines(session, ("garlic", 2.0, "clove"))
    shopping.add_recipe_to_list(session, r1, 1.0)
    r2 = _make_recipe_with_lines(session, ("garlic", 1.0, "head"))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 2
    units = sorted(r.unit for r in rows)
    assert units == ["clove", "head"]


def test_none_quantity_does_not_merge_numerically(session):
    r1 = _make_recipe_with_lines(session, ("salt", None, None))
    shopping.add_recipe_to_list(session, r1, 1.0)
    r2 = _make_recipe_with_lines(session, ("salt", None, None))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 2
    assert all(r.quantity is None for r in rows)


def test_checked_items_do_not_merge_with_new_ones(session):
    r1 = _make_recipe_with_lines(session, ("onion", 1.0, "cup"))
    shopping.add_recipe_to_list(session, r1, 1.0)

    existing = session.exec(select(ShoppingListItem)).one()
    existing.checked = True
    session.add(existing)
    session.commit()

    r2 = _make_recipe_with_lines(session, ("onion", 1.0, "cup"))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 2
    checked = [r for r in rows if r.checked]
    unchecked = [r for r in rows if not r.checked]
    assert len(checked) == 1 and checked[0].quantity == 1.0
    assert len(unchecked) == 1 and unchecked[0].quantity == 1.0


def test_multiplier_scales_quantity_before_merging(session):
    recipe_id = _make_recipe_with_lines(session, ("butter", 2.0, "tbsp"))
    shopping.add_recipe_to_list(session, recipe_id, 2.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 1
    assert rows[0].quantity == pytest.approx(4.0)
    assert rows[0].unit == "tbsp"


def test_different_names_do_not_merge(session):
    r1 = _make_recipe_with_lines(session, ("onion", 1.0, "cup"))
    shopping.add_recipe_to_list(session, r1, 1.0)
    r2 = _make_recipe_with_lines(session, ("carrot", 1.0, "cup"))
    shopping.add_recipe_to_list(session, r2, 1.0)

    rows = session.exec(select(ShoppingListItem)).all()
    assert len(rows) == 2


# --- parse_manual_item -------------------------------------------------------


def test_parse_manual_item_with_unit():
    quantity, unit, name = shopping.parse_manual_item("2 lb chicken thighs")
    assert quantity == 2.0
    assert unit == "lb"
    assert name == "chicken thighs"


def test_parse_manual_item_without_number():
    quantity, unit, name = shopping.parse_manual_item("paper towels")
    assert quantity is None
    assert unit is None
    assert name == "paper towels"


def test_parse_manual_item_with_fraction():
    quantity, unit, name = shopping.parse_manual_item("1/2 cup sugar")
    assert quantity == pytest.approx(0.5)
    assert unit == "cup"
    assert name == "sugar"


def test_parse_manual_item_unrecognized_unit_folds_into_name():
    quantity, unit, name = shopping.parse_manual_item("3 large eggs")
    assert quantity == 3.0
    assert unit is None
    assert name == "large eggs"


# --- export_text -------------------------------------------------------------


def test_export_text_format(session):
    recipe_id = _make_recipe_with_lines(
        session, ("onion", 1.5, "cup"), ("salt", None, None)
    )
    shopping.add_recipe_to_list(session, recipe_id, 1.0)

    text = shopping.export_text(session)
    lines = text.split("\n")
    assert "onion — 1 1/2 cup" in lines
    assert "salt" in lines


def test_export_text_excludes_checked_items(session):
    recipe_id = _make_recipe_with_lines(session, ("onion", 1.0, "cup"))
    shopping.add_recipe_to_list(session, recipe_id, 1.0)

    item = session.exec(select(ShoppingListItem)).one()
    item.checked = True
    session.add(item)
    session.commit()

    text = shopping.export_text(session)
    assert text == ""


# --- shopping list page render -----------------------------------------------


def test_shopping_page_renders_copy_reminders_button(client):
    resp = client.get("/shopping-list")
    assert resp.status_code == 200
    assert 'id="copy-reminders-btn"' in resp.text
    assert "Copy for Apple Reminders" in resp.text


def test_shopping_page_renders_toast_div(client):
    resp = client.get("/shopping-list")
    assert resp.status_code == 200
    assert 'id="toast"' in resp.text
