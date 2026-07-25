import io

import pytest
from PIL import Image
from sqlmodel import Session, select

from app.models import Cookbook, IngredientLine, Recipe, RecipeTag, Tag
from app.routers import recipes as recipes_router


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


RECIPE_PAYLOAD = {
    "title": "Tomato Soup",
    "servings": 4,
    "page_number": 12,
    "cookbook_id": None,
    "notes": "Great with grilled cheese.",
    "tags": ["Soup", "soup", "Weeknight"],
    "ingredients": [
        {"quantity": 2.0, "unit": "cup", "name": "tomato", "note": "diced"},
        {"quantity": None, "unit": None, "name": "salt", "note": "to taste"},
    ],
    "steps": ["Simmer the tomatoes.", "Blend until smooth."],
    "source_photos": ["photos/00000000-0000-0000-0000-000000000000.jpg"],
}


def test_scan_page_and_new_recipe_form_render(client):
    scan_resp = client.get("/scan")
    assert scan_resp.status_code == 200
    assert 'id="start-scan-btn"' in scan_resp.text
    assert 'id="next-recipe-btn"' in scan_resp.text
    assert 'id="done-scanning-btn"' in scan_resp.text
    assert 'id="queue-list"' in scan_resp.text

    new_form_resp = client.get("/recipes/new")
    assert new_form_resp.status_code == 200
    assert 'id="start-scan-btn"' not in new_form_resp.text


def test_create_recipe_via_api(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    assert resp.status_code == 200
    recipe_id = resp.json()["id"]

    edit_page = client.get(f"/recipes/{recipe_id}/edit")
    assert edit_page.status_code == 200
    assert "Tomato Soup" in edit_page.text

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.servings == 4
        assert recipe.notes == "Great with grilled cheese."
        assert recipe.steps == ["Simmer the tomatoes.", "Blend until smooth."]

        lines = verify_session.exec(
            select(IngredientLine)
            .where(IngredientLine.recipe_id == recipe_id)
            .order_by(IngredientLine.position)
        ).all()
        assert [line.name for line in lines] == ["tomato", "salt"]
        assert lines[0].note == "diced"
        assert lines[1].quantity is None

        tag_names = sorted(
            verify_session.exec(
                select(Tag.name)
                .join(RecipeTag, RecipeTag.tag_id == Tag.id)
                .where(RecipeTag.recipe_id == recipe_id)
            ).all()
        )
        assert tag_names == ["soup", "weeknight"]


def test_create_recipe_is_atomic_when_tag_sync_fails(client, engine, monkeypatch):
    # Reproduces a real bug: create_recipe used to commit the Recipe row, then add
    # ingredients/tags and commit again -- a failure in between left a committed
    # recipe with no ingredients or tags. It should be a single transaction, so a
    # failure partway through must roll back the recipe insert too.
    def boom(*args, **kwargs):
        raise RuntimeError("tag sync failed")

    monkeypatch.setattr(recipes_router, "_sync_tags", boom)

    with pytest.raises(RuntimeError):
        client.post("/api/recipes", json=RECIPE_PAYLOAD)

    with Session(engine) as verify_session:
        assert verify_session.exec(select(Recipe)).all() == []
        assert verify_session.exec(select(IngredientLine)).all() == []


def test_create_recipe_with_ratings_and_cook_time(client, engine):
    payload = dict(RECIPE_PAYLOAD)
    payload["cook_time_minutes"] = 40
    payload["overall_rating"] = 5
    payload["taste_rating"] = 4
    payload["effort_rating"] = 2

    resp = client.post("/api/recipes", json=payload)
    assert resp.status_code == 200
    recipe_id = resp.json()["id"]

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.cook_time_minutes == 40
        assert recipe.overall_rating == 5
        assert recipe.taste_rating == 4
        assert recipe.effort_rating == 2

    detail = client.get(f"/recipes/{recipe_id}")
    assert "40 min" in detail.text
    assert "Medium-Low" in detail.text
    # Ratings now render as the inline-editable star/effort-slider widgets (pre-filled
    # server-side) rather than the old read-only star_display() glyph string.
    assert 'id="detail-overall-rating" data-value="5"' in detail.text
    assert 'id="detail-taste-rating" data-value="4"' in detail.text
    assert 'id="detail-effort-rating" data-value="2"' in detail.text
    # The effort slider's thumb is seeded to the actual rating (not the unset default of
    # 3) and the container isn't in its muted "unset" state.
    assert 'class="effort-slider" id="detail-effort-rating"' in detail.text
    assert 'class="effort-slider-input" min="1" max="5" step="1" value="2"' in detail.text


def test_create_recipe_ratings_and_cook_time_default_to_none(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.cook_time_minutes is None
        assert recipe.overall_rating is None
        assert recipe.taste_rating is None
        assert recipe.effort_rating is None

    detail = client.get(f"/recipes/{recipe_id}")
    # An unrated recipe must still render all three inline-editable widgets (they used
    # to be hidden entirely by an `{% if %}` around the whole ratings block) so it can
    # be rated in place without opening the edit form.
    assert 'id="detail-overall-rating"' in detail.text
    assert 'id="detail-taste-rating"' in detail.text
    assert 'id="detail-effort-rating"' in detail.text
    assert "filled" not in detail.text
    # Unrated effort renders the slider in its muted "unset" state, thumb parked at the
    # midpoint (3) rather than at any real rating, with the clear button hidden.
    assert 'class="effort-slider unset" id="detail-effort-rating" data-value=""' in detail.text
    assert 'class="effort-slider-input" min="1" max="5" step="1" value="3"' in detail.text
    assert "Not rated" in detail.text


def test_update_recipe_ratings_and_cook_time(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    updated_payload = dict(RECIPE_PAYLOAD)
    updated_payload["cook_time_minutes"] = 90
    updated_payload["overall_rating"] = 3
    updated_payload["taste_rating"] = 3
    updated_payload["effort_rating"] = 5

    put_resp = client.put(f"/api/recipes/{recipe_id}", json=updated_payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.cook_time_minutes == 90
        assert recipe.overall_rating == 3
        assert recipe.effort_rating == 5

    detail = client.get(f"/recipes/{recipe_id}")
    assert "1h 30m" in detail.text
    assert "High" in detail.text


def test_create_recipe_with_diets(client, engine):
    payload = dict(RECIPE_PAYLOAD)
    payload["diets"] = [
        {"diet": "vegetarian", "modified": False},
        {"diet": "gluten_free", "modified": True},
    ]

    resp = client.post("/api/recipes", json=payload)
    assert resp.status_code == 200
    recipe_id = resp.json()["id"]

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.diets == [
            {"diet": "vegetarian", "modified": False},
            {"diet": "gluten_free", "modified": True},
        ]

    detail = client.get(f"/recipes/{recipe_id}")
    assert "Vegetarian" in detail.text
    assert "Gluten-Free (if modified)" in detail.text


def test_create_recipe_ignores_unknown_and_duplicate_diets(client, engine):
    payload = dict(RECIPE_PAYLOAD)
    payload["diets"] = [
        {"diet": "vegan", "modified": False},
        {"diet": "vegan", "modified": True},
        {"diet": "keto", "modified": False},
    ]

    resp = client.post("/api/recipes", json=payload)
    recipe_id = resp.json()["id"]

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.diets == [{"diet": "vegan", "modified": False}]


def test_update_recipe_diets(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    updated_payload = dict(RECIPE_PAYLOAD)
    updated_payload["diets"] = [{"diet": "dairy_free", "modified": False}]
    put_resp = client.put(f"/api/recipes/{recipe_id}", json=updated_payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.diets == [{"diet": "dairy_free", "modified": False}]

    edit_page = client.get(f"/recipes/{recipe_id}/edit")
    assert '"diet": "dairy_free"' in edit_page.text


def test_update_recipe_via_api(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    updated_payload = dict(RECIPE_PAYLOAD)
    updated_payload["title"] = "Tomato Soup v2"
    updated_payload["tags"] = ["soup", "vegetarian"]
    updated_payload["ingredients"] = [
        {"quantity": 1.0, "unit": "lb", "name": "canned tomato", "note": None},
    ]

    put_resp = client.put(f"/api/recipes/{recipe_id}", json=updated_payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.title == "Tomato Soup v2"

        lines = verify_session.exec(
            select(IngredientLine).where(IngredientLine.recipe_id == recipe_id)
        ).all()
        assert [line.name for line in lines] == ["canned tomato"]

        tag_names = sorted(
            verify_session.exec(
                select(Tag.name)
                .join(RecipeTag, RecipeTag.tag_id == Tag.id)
                .where(RecipeTag.recipe_id == recipe_id)
            ).all()
        )
        assert tag_names == ["soup", "vegetarian"]


def test_update_recipe_404(client):
    resp = client.put("/api/recipes/999", json=RECIPE_PAYLOAD)
    assert resp.status_code == 404


def test_patch_recipe_ratings_sets_all_three(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    patch_resp = client.patch(
        f"/api/recipes/{recipe_id}/ratings",
        json={"overall_rating": 4, "taste_rating": 5, "effort_rating": 2},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json() == {
        "id": recipe_id,
        "overall_rating": 4,
        "taste_rating": 5,
        "effort_rating": 2,
    }

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.overall_rating == 4
        assert recipe.taste_rating == 5
        assert recipe.effort_rating == 2


def test_patch_recipe_ratings_with_nulls_clears_them(client, engine):
    payload = dict(RECIPE_PAYLOAD)
    payload["overall_rating"] = 3
    payload["taste_rating"] = 3
    payload["effort_rating"] = 3
    resp = client.post("/api/recipes", json=payload)
    recipe_id = resp.json()["id"]

    patch_resp = client.patch(
        f"/api/recipes/{recipe_id}/ratings",
        json={"overall_rating": None, "taste_rating": None, "effort_rating": None},
    )
    assert patch_resp.status_code == 200

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.overall_rating is None
        assert recipe.taste_rating is None
        assert recipe.effort_rating is None


def test_patch_recipe_ratings_out_of_range_422s_and_persists_nothing(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    patch_resp = client.patch(
        f"/api/recipes/{recipe_id}/ratings",
        json={"overall_rating": 6, "taste_rating": 3, "effort_rating": 3},
    )
    assert patch_resp.status_code == 422

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.overall_rating is None
        assert recipe.taste_rating is None
        assert recipe.effort_rating is None


def test_patch_recipe_ratings_404(client):
    resp = client.patch(
        "/api/recipes/999/ratings",
        json={"overall_rating": 3, "taste_rating": 3, "effort_rating": 3},
    )
    assert resp.status_code == 404


def test_create_recipe_defaults_cooked_false_and_can_set_true(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cooked is False

    cooked_payload = dict(RECIPE_PAYLOAD)
    cooked_payload["title"] = "Cooked Soup"
    cooked_payload["cooked"] = True
    cooked_id = client.post("/api/recipes", json=cooked_payload).json()["id"]
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, cooked_id).cooked is True

    # the edit form seeds the checkbox from the persisted value
    edit_page = client.get(f"/recipes/{cooked_id}/edit")
    assert '"cooked": true' in edit_page.text


def test_update_recipe_toggles_cooked(client, engine):
    recipe_id = client.post("/api/recipes", json=RECIPE_PAYLOAD).json()["id"]

    updated = dict(RECIPE_PAYLOAD)
    updated["cooked"] = True
    assert client.put(f"/api/recipes/{recipe_id}", json=updated).status_code == 200
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cooked is True

    updated["cooked"] = False
    assert client.put(f"/api/recipes/{recipe_id}", json=updated).status_code == 200
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cooked is False


def test_patch_recipe_cooked(client, engine):
    recipe_id = client.post("/api/recipes", json=RECIPE_PAYLOAD).json()["id"]

    patch_resp = client.patch(f"/api/recipes/{recipe_id}/cooked", json={"cooked": True})
    assert patch_resp.status_code == 200
    assert patch_resp.json() == {"id": recipe_id, "cooked": True}
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cooked is True

    patch_resp = client.patch(f"/api/recipes/{recipe_id}/cooked", json={"cooked": False})
    assert patch_resp.json() == {"id": recipe_id, "cooked": False}
    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).cooked is False


def test_patch_recipe_cooked_404(client):
    resp = client.patch("/api/recipes/999/cooked", json={"cooked": True})
    assert resp.status_code == 404


def test_recipes_list_filter_by_cooked(client):
    _create_recipe(client, title="Made It", cooked=True)
    _create_recipe(client, title="Not Yet", cooked=False)

    all_resp = client.get("/recipes")
    assert "Made It" in all_resp.text and "Not Yet" in all_resp.text

    cooked_resp = client.get("/recipes", params={"cooked": "1"})
    assert "Made It" in cooked_resp.text
    assert "Not Yet" not in cooked_resp.text

    not_cooked_resp = client.get("/recipes", params={"cooked": "0"})
    assert "Not Yet" in not_cooked_resp.text
    assert "Made It" not in not_cooked_resp.text


def test_delete_recipe_cascades_ingredients_and_tags(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    # A second recipe also carries the "soup" tag, so we can tell a still-referenced
    # tag surviving apart from an orphaned one being garbage collected.
    other_payload = dict(RECIPE_PAYLOAD)
    other_payload["title"] = "Other Soup"
    other_payload["tags"] = ["soup"]
    client.post("/api/recipes", json=other_payload)

    delete_resp = client.post(f"/recipes/{recipe_id}/delete", follow_redirects=False)
    assert delete_resp.status_code == 303
    assert delete_resp.headers["location"] == "/"

    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id) is None
        assert (
            verify_session.exec(
                select(IngredientLine).where(IngredientLine.recipe_id == recipe_id)
            ).all()
            == []
        )
        assert (
            verify_session.exec(
                select(RecipeTag).where(RecipeTag.recipe_id == recipe_id)
            ).all()
            == []
        )
        # "soup" is still referenced by the other recipe, so it survives.
        assert verify_session.exec(select(Tag).where(Tag.name == "soup")).first() is not None
        # "weeknight" was only used by the deleted recipe, so it's garbage collected.
        assert verify_session.exec(select(Tag).where(Tag.name == "weeknight")).first() is None


def test_delete_recipe_removes_orphaned_tag_from_filter_chips(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    recipes_page = client.get("/recipes")
    assert "weeknight" in recipes_page.text

    client.post(f"/recipes/{recipe_id}/delete", follow_redirects=False)

    with Session(engine) as verify_session:
        assert verify_session.exec(select(Tag).where(Tag.name == "weeknight")).first() is None

    recipes_page = client.get("/recipes")
    assert "weeknight" not in recipes_page.text


def test_update_recipe_gcs_tag_dropped_by_retag(client, engine):
    resp = client.post("/api/recipes", json=RECIPE_PAYLOAD)
    recipe_id = resp.json()["id"]

    updated_payload = dict(RECIPE_PAYLOAD)
    updated_payload["tags"] = ["soup"]
    put_resp = client.put(f"/api/recipes/{recipe_id}", json=updated_payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        # "soup" is still used by the recipe.
        assert verify_session.exec(select(Tag).where(Tag.name == "soup")).first() is not None
        # "weeknight" was dropped from the recipe's tags and used nowhere else now.
        assert verify_session.exec(select(Tag).where(Tag.name == "weeknight")).first() is None


def test_delete_recipe_404(client):
    resp = client.post("/recipes/999/delete")
    assert resp.status_code == 404


def _create_recipe(client, **overrides):
    payload = {
        "title": "Recipe",
        "servings": None,
        "page_number": None,
        "cookbook_id": None,
        "notes": None,
        "tags": [],
        "ingredients": [],
        "steps": [],
        "source_photos": [],
    }
    payload.update(overrides)
    resp = client.post("/api/recipes", json=payload)
    assert resp.status_code == 200
    return resp.json()["id"]


def _seed_search_recipes(client):
    tomato_soup_id = _create_recipe(
        client,
        title="Tomato Soup",
        tags=["soup"],
        ingredients=[
            {"quantity": 1.0, "unit": "cup", "name": "onion", "note": None},
            {"quantity": 2.0, "unit": "cup", "name": "tomato", "note": None},
        ],
        steps=["Simmer everything."],
    )
    veggie_stew_id = _create_recipe(
        client,
        title="Veggie Stew",
        tags=["soup"],
        ingredients=[{"quantity": 1.0, "unit": "cup", "name": "carrot", "note": None}],
    )
    onion_rings_id = _create_recipe(
        client,
        title="Onion Rings",
        tags=["snack"],
        ingredients=[{"quantity": 3.0, "unit": None, "name": "onion", "note": "sliced"}],
    )
    return tomato_soup_id, veggie_stew_id, onion_rings_id


def test_recipes_list_filter_by_title(client):
    _seed_search_recipes(client)

    resp = client.get("/recipes", params={"q": "tomato"})
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "Veggie Stew" not in resp.text
    assert "Onion Rings" not in resp.text


def test_recipes_list_filter_by_ingredient(client):
    _seed_search_recipes(client)

    resp = client.get("/recipes", params={"ingredient": "onion"})
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "Onion Rings" in resp.text
    assert "Veggie Stew" not in resp.text


def test_recipes_list_filter_by_tag_and_ingredient_combined(client):
    _seed_search_recipes(client)

    resp = client.get("/recipes", params={"tag": "soup", "ingredient": "onion"})
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "Veggie Stew" not in resp.text
    assert "Onion Rings" not in resp.text


def test_recipes_list_filter_by_diet(client):
    _create_recipe(
        client,
        title="Tomato Soup",
        diets=[{"diet": "vegan", "modified": False}],
    )
    _create_recipe(
        client,
        title="Veggie Stew",
        diets=[{"diet": "vegetarian", "modified": False}, {"diet": "gluten_free", "modified": True}],
    )
    _create_recipe(client, title="Onion Rings")

    resp = client.get("/recipes", params={"diet": "vegan"})
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "Veggie Stew" not in resp.text
    assert "Onion Rings" not in resp.text

    resp = client.get("/recipes", params={"diet": "gluten_free"})
    assert "Veggie Stew" in resp.text
    assert "Tomato Soup" not in resp.text


def test_recipes_list_filter_by_multiple_diets_is_any_match(client):
    _create_recipe(client, title="Vegan Soup", diets=[{"diet": "vegan", "modified": False}])
    _create_recipe(
        client, title="Vegetarian Stew", diets=[{"diet": "vegetarian", "modified": False}]
    )
    _create_recipe(client, title="Meat Chili")

    resp = client.get("/recipes", params={"diet": ["vegan", "vegetarian"]})
    assert resp.status_code == 200
    assert "Vegan Soup" in resp.text
    assert "Vegetarian Stew" in resp.text
    assert "Meat Chili" not in resp.text


def test_recipes_list_filter_by_diet_and_tag_combined(client):
    _create_recipe(
        client,
        title="Tomato Soup",
        tags=["soup"],
        diets=[{"diet": "vegan", "modified": False}],
    )
    _create_recipe(
        client,
        title="Veggie Stew",
        tags=["soup"],
        diets=[{"diet": "vegetarian", "modified": False}],
    )
    _create_recipe(
        client,
        title="Vegan Snack",
        tags=["snack"],
        diets=[{"diet": "vegan", "modified": False}],
    )

    resp = client.get("/recipes", params={"tag": "soup", "diet": "vegan"})
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "Veggie Stew" not in resp.text
    assert "Vegan Snack" not in resp.text


def test_recipes_list_and_thumbnails_show_overall_rating(client):
    _create_recipe(client, title="Rated Soup", overall_rating=4)
    _create_recipe(client, title="Unrated Stew")

    resp = client.get("/recipes")
    # the table, mobile list, and thumbnail view all render server-side (toggled via
    # CSS/JS), so the rating appears once in each
    assert resp.text.count("★★★★☆") == 3


def test_recipes_list_filter_by_minimum_rating(client):
    _create_recipe(client, title="Great Soup", overall_rating=5)
    _create_recipe(client, title="Okay Soup", overall_rating=3)
    _create_recipe(client, title="Unrated Soup")

    resp = client.get("/recipes", params={"rating_min": 4})
    assert "Great Soup" in resp.text
    assert "Okay Soup" not in resp.text
    assert "Unrated Soup" not in resp.text


def test_recipes_list_filter_by_cook_time_range(client):
    _create_recipe(client, title="Quick Soup", cook_time_minutes=15)
    _create_recipe(client, title="Slow Soup", cook_time_minutes=120)
    _create_recipe(client, title="Too Quick Soup", cook_time_minutes=2)
    _create_recipe(client, title="No Time Soup")

    resp = client.get("/recipes", params={"cook_time_min": 5, "cook_time_max": 30})
    assert "Quick Soup" in resp.text
    assert "Slow Soup" not in resp.text
    assert "Too Quick Soup" not in resp.text
    assert "No Time Soup" not in resp.text

    resp = client.get("/recipes", params={"cook_time_max": 30})
    assert "Quick Soup" in resp.text
    assert "Too Quick Soup" in resp.text
    assert "Slow Soup" not in resp.text


def test_recipes_list_filter_by_effort_range_and_rating_combined(client):
    _create_recipe(client, title="Easy Great Soup", effort_rating=1, overall_rating=5)
    _create_recipe(client, title="Hard Great Soup", effort_rating=5, overall_rating=5)
    _create_recipe(client, title="Easy Bad Soup", effort_rating=1, overall_rating=2)

    resp = client.get(
        "/recipes",
        params={"effort_max": 2, "rating_min": 4},
    )
    assert "Easy Great Soup" in resp.text
    assert "Hard Great Soup" not in resp.text
    assert "Easy Bad Soup" not in resp.text


def test_recipes_list_sort_by_cook_time(client):
    _create_recipe(client, title="Slow Recipe", cook_time_minutes=90)
    _create_recipe(client, title="Fast Recipe", cook_time_minutes=10)
    _create_recipe(client, title="No Time Recipe")

    resp = client.get("/recipes", params={"sort": "cook_time"})
    order = [
        resp.text.index("Fast Recipe"),
        resp.text.index("Slow Recipe"),
        resp.text.index("No Time Recipe"),
    ]
    assert order == sorted(order)


def test_recipes_list_tolerates_empty_filter_fields_from_form_submission(client):
    # Reproduces a real bug: the filter dropdowns and sort/direction selects all live in
    # one <form>, so submitting it (e.g. via the auto-submitting sort selects) sends every
    # field, including untouched ones as empty strings rather than omitting them.
    _create_recipe(client, title="Fast Recipe", cook_time_minutes=10)
    _create_recipe(client, title="Slow Recipe", cook_time_minutes=90)

    resp = client.get(
        "/recipes",
        params={
            "rating_min": "",
            "cook_time_min": "",
            "cook_time_max": "",
            "effort_min": "",
            "effort_max": "",
            "sort": "cook_time",
            "direction": "asc",
        },
    )
    assert resp.status_code == 200
    assert resp.text.index("Fast Recipe") < resp.text.index("Slow Recipe")


def test_recipes_list_sort_combined_with_tag_filter_and_join(client):
    _create_recipe(client, title="Tagged Slow", tags=["dinner"], cook_time_minutes=90)
    _create_recipe(client, title="Tagged Fast", tags=["dinner"], cook_time_minutes=5)
    _create_recipe(client, title="Untagged Fast", cook_time_minutes=1)

    resp = client.get("/recipes", params={"tag": "dinner", "sort": "cook_time"})
    assert resp.status_code == 200
    assert resp.text.index("Tagged Fast") < resp.text.index("Tagged Slow")
    assert "Untagged Fast" not in resp.text


def _create_cookbook(client, title):
    resp = client.post("/cookbooks/new", data={"title": title}, follow_redirects=False)
    assert resp.status_code == 303
    return int(resp.headers["location"].rsplit("/", 1)[-1])


def test_cookbook_detail_default_sort_is_by_page_number(client, engine):
    cookbook_id = _create_cookbook(client, "Sort Test Cookbook")
    _create_recipe(client, title="Page Twenty", cookbook_id=cookbook_id, page_number=20)
    _create_recipe(client, title="Page Five", cookbook_id=cookbook_id, page_number=5)
    _create_recipe(client, title="No Page", cookbook_id=cookbook_id)

    resp = client.get(f"/cookbooks/{cookbook_id}")
    assert resp.status_code == 200
    order = [
        resp.text.index("Page Five"),
        resp.text.index("Page Twenty"),
        resp.text.index("No Page"),
    ]
    assert order == sorted(order)


def test_cookbook_detail_sort_by_rating(client):
    cookbook_id = _create_cookbook(client, "Rating Sort Cookbook")
    _create_recipe(client, title="Low Rated", cookbook_id=cookbook_id, overall_rating=2)
    _create_recipe(client, title="High Rated", cookbook_id=cookbook_id, overall_rating=5)
    _create_recipe(client, title="No Rating", cookbook_id=cookbook_id)

    resp = client.get(f"/cookbooks/{cookbook_id}", params={"sort": "rating"})
    order = [
        resp.text.index("High Rated"),
        resp.text.index("Low Rated"),
        resp.text.index("No Rating"),
    ]
    assert order == sorted(order)


def test_cookbook_detail_manual_sort_and_move(client):
    cookbook_id = _create_cookbook(client, "Manual Sort Cookbook")
    first_id = _create_recipe(client, title="First Added", cookbook_id=cookbook_id)
    second_id = _create_recipe(client, title="Second Added", cookbook_id=cookbook_id)

    resp = client.get(f"/cookbooks/{cookbook_id}", params={"sort": "manual"})
    assert resp.text.index("First Added") < resp.text.index("Second Added")
    assert 'name="direction" value="up"' in resp.text

    move_resp = client.post(
        f"/recipes/{second_id}/move", data={"direction": "up"}, follow_redirects=False
    )
    assert move_resp.status_code == 303
    assert move_resp.headers["location"] == f"/cookbooks/{cookbook_id}?sort=manual"

    resp = client.get(f"/cookbooks/{cookbook_id}", params={"sort": "manual"})
    assert resp.text.index("Second Added") < resp.text.index("First Added")

    # moving the top item further up is a no-op, not an error
    noop_resp = client.post(
        f"/recipes/{second_id}/move", data={"direction": "up"}, follow_redirects=False
    )
    assert noop_resp.status_code == 303
    _ = first_id  # keep reference for clarity; ordering already asserted above


def test_update_recipe_moving_cookbook_gets_next_manual_position(client, engine):
    source_id = _create_cookbook(client, "Source Cookbook")
    dest_id = _create_cookbook(client, "Destination Cookbook")

    # Destination already has two recipes occupying manual positions 1 and 2.
    _create_recipe(client, title="Dest First", cookbook_id=dest_id)
    _create_recipe(client, title="Dest Second", cookbook_id=dest_id)

    moving_id = _create_recipe(client, title="Moving Recipe", cookbook_id=source_id)

    payload = dict(RECIPE_PAYLOAD)
    payload["title"] = "Moving Recipe"
    payload["cookbook_id"] = dest_id
    put_resp = client.put(f"/api/recipes/{moving_id}", json=payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        moved = verify_session.get(Recipe, moving_id)
        assert moved.cookbook_id == dest_id
        assert moved.manual_position == 3

        dest_recipes = verify_session.exec(
            select(Recipe).where(Recipe.cookbook_id == dest_id)
        ).all()
        positions = [r.manual_position for r in dest_recipes]
        assert len(positions) == len(set(positions)), "manual_position collided in destination"


def test_update_recipe_same_cookbook_keeps_manual_position(client, engine):
    cookbook_id = _create_cookbook(client, "Stable Cookbook")
    recipe_id = _create_recipe(client, title="Stays Put", cookbook_id=cookbook_id)

    with Session(engine) as verify_session:
        original_position = verify_session.get(Recipe, recipe_id).manual_position

    payload = dict(RECIPE_PAYLOAD)
    payload["title"] = "Stays Put"
    payload["cookbook_id"] = cookbook_id
    put_resp = client.put(f"/api/recipes/{recipe_id}", json=payload)
    assert put_resp.status_code == 200

    with Session(engine) as verify_session:
        assert verify_session.get(Recipe, recipe_id).manual_position == original_position


def test_cookbook_detail_shows_overall_rating(client):
    cookbook_id = _create_cookbook(client, "Ratings Display Cookbook")
    _create_recipe(client, title="Great Soup", cookbook_id=cookbook_id, overall_rating=3)

    resp = client.get(f"/cookbooks/{cookbook_id}")
    assert "★★★☆☆" in resp.text


def test_recipes_list_no_results(client):
    _seed_search_recipes(client)

    resp = client.get("/recipes", params={"q": "nonexistentxyz"})
    assert resp.status_code == 200
    assert "No recipes match your search" in resp.text


def test_recipe_detail_200_with_fields(client):
    tomato_soup_id, _, _ = _seed_search_recipes(client)

    resp = client.get(f"/recipes/{tomato_soup_id}")
    assert resp.status_code == 200
    assert "Tomato Soup" in resp.text
    assert "onion" in resp.text
    assert "Simmer everything." in resp.text
    assert "soup" in resp.text


def test_recipe_detail_404(client):
    resp = client.get("/recipes/999")
    assert resp.status_code == 404


def test_crop_photo_updates_cookbook_cover(client, engine):
    cookbook_resp = client.post(
        "/cookbooks/new",
        data={"title": "Crop Test Book"},
        files={"cover": ("cover.png", _make_png_bytes(), "image/png")},
        follow_redirects=False,
    )
    cookbook_id = int(cookbook_resp.headers["location"].rsplit("/", 1)[-1])
    detail = client.get(f"/cookbooks/{cookbook_id}")
    cover_photo_path = "photos/" + detail.text.split('src="/photos/')[1].split('"')[0]

    resp = client.post(
        "/api/photos/crop",
        json={
            "source_path": cover_photo_path,
            "box": [0, 0, 5, 5],
            "angle": 0,
            "target": "cookbook_cover",
            "target_id": cookbook_id,
        },
    )
    assert resp.status_code == 200
    new_path = resp.json()["path"]
    assert new_path != cover_photo_path

    with Session(engine) as verify_session:
        cookbook = verify_session.get(Cookbook, cookbook_id)
        assert cookbook.cover_image == new_path


def test_crop_photo_updates_recipe_thumbnail(client, engine):
    cookbook_resp = client.post(
        "/cookbooks/new",
        data={"title": "Another Book"},
        files={"cover": ("cover.png", _make_png_bytes(), "image/png")},
        follow_redirects=False,
    )
    detail = client.get(cookbook_resp.headers["location"])
    photo_path = "photos/" + detail.text.split('src="/photos/')[1].split('"')[0]

    recipe_id = _create_recipe(client, title="Thumbnail Test Recipe")

    resp = client.post(
        "/api/photos/crop",
        json={
            "source_path": photo_path,
            "box": [0, 0, 5, 5],
            "angle": 90,
            "target": "recipe_thumbnail",
            "target_id": recipe_id,
        },
    )
    assert resp.status_code == 200
    new_path = resp.json()["path"]

    with Session(engine) as verify_session:
        recipe = verify_session.get(Recipe, recipe_id)
        assert recipe.thumbnail == new_path


def test_crop_photo_without_target_id_only_returns_path(client, engine):
    cookbook_resp = client.post(
        "/cookbooks/new",
        data={"title": "Unsaved Recipe Photo Book"},
        files={"cover": ("cover.png", _make_png_bytes(), "image/png")},
        follow_redirects=False,
    )
    detail = client.get(cookbook_resp.headers["location"])
    photo_path = "photos/" + detail.text.split('src="/photos/')[1].split('"')[0]

    resp = client.post(
        "/api/photos/crop",
        json={
            "source_path": photo_path,
            "box": [0, 0, 5, 5],
            "angle": 0,
            "target": "recipe_thumbnail",
        },
    )
    assert resp.status_code == 200
    assert "path" in resp.json()


def test_crop_photo_invalid_source_path_400(client):
    resp = client.post(
        "/api/photos/crop",
        json={
            "source_path": "photos/../../etc/passwd",
            "box": [0, 0, 5, 5],
            "angle": 0,
            "target": "cookbook_cover",
        },
    )
    assert resp.status_code == 400


def test_crop_photo_missing_target_id_404(client):
    cookbook_resp = client.post(
        "/cookbooks/new",
        data={"title": "Yet Another Book"},
        files={"cover": ("cover.png", _make_png_bytes(), "image/png")},
        follow_redirects=False,
    )
    detail = client.get(cookbook_resp.headers["location"])
    photo_path = "photos/" + detail.text.split('src="/photos/')[1].split('"')[0]

    resp = client.post(
        "/api/photos/crop",
        json={
            "source_path": photo_path,
            "box": [0, 0, 5, 5],
            "angle": 0,
            "target": "cookbook_cover",
            "target_id": 999,
        },
    )
    assert resp.status_code == 404


def test_cooking_mode_renders_for_real_recipe(client):
    recipe_id = _create_recipe(
        client,
        title="Cook Along",
        steps=["Step one.", "Step two.", "Step three."],
    )

    resp = client.get(f"/recipes/{recipe_id}/cook")
    assert resp.status_code == 200
    assert "Step one." in resp.text
    assert "Step two." in resp.text
    assert 'id="cooking-prev-btn"' in resp.text
    assert 'id="cooking-next-btn"' in resp.text
    assert 'id="toggle-ingredients-btn"' in resp.text


def test_cooking_mode_404_for_missing_recipe(client):
    resp = client.get("/recipes/999/cook")
    assert resp.status_code == 404


def test_cooking_mode_handles_no_steps(client):
    recipe_id = _create_recipe(client, title="No Steps Recipe", steps=[])

    resp = client.get(f"/recipes/{recipe_id}/cook")
    assert resp.status_code == 200
    assert "no steps to cook" in resp.text.lower()
