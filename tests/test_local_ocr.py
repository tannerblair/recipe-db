from app import local_ocr

CLEAN_TEXT = """Tomato Soup
SERVES 4
COOK TIME: 25 minutes

2 cups diced tomato
1 tbsp olive oil
1 clove garlic

1. Heat the oil in a pot.
2. Add the tomato and garlic.
3. Simmer for 20 minutes.
"""

MESSY_TEXT = """arroz con gandules
2 teaspoons olive oil
It's not every day that I crave rice
1/3 cup diced onion
but when I do it's always Arroz con Gandules
1. Warm the oil in a pot.
3 cups water
2. Add the peas and water.
"""


def test_heuristic_parse_clean_layout():
    result = local_ocr.heuristic_parse(CLEAN_TEXT)

    assert result.title == "Tomato Soup"
    assert result.servings == 4
    assert result.cook_time_minutes == 25

    ingredient_names = [i.name for i in result.ingredients]
    assert "diced tomato" in ingredient_names
    assert "olive oil" in ingredient_names
    # "clove" isn't a recognized unit (SPEC §7 count-type), so parse_manual_item
    # folds it into the name rather than treating it as a separate unit.
    assert "clove garlic" in ingredient_names

    assert result.steps == [
        "Heat the oil in a pot.",
        "Add the tomato and garlic.",
        "Simmer for 20 minutes.",
    ]


def test_heuristic_parse_messy_layout_skips_narrative_lines():
    result = local_ocr.heuristic_parse(MESSY_TEXT)

    assert result.title == "arroz con gandules"

    ingredient_names = [i.name for i in result.ingredients]
    assert "olive oil" in ingredient_names
    assert "diced onion" in ingredient_names
    assert "water" in ingredient_names
    # Narrative sentences (no leading number) must not become ingredients.
    assert not any("crave rice" in name for name in ingredient_names)

    assert result.steps == ["Warm the oil in a pot.", "Add the peas and water."]


def test_heuristic_parse_empty_text_returns_blank_recipe():
    result = local_ocr.heuristic_parse("")

    assert result.title == ""
    assert result.servings is None
    assert result.cook_time_minutes is None
    assert result.ingredients == []
    assert result.steps == []


def test_heuristic_parse_distinguishes_qty_unit_line_from_numbered_step():
    result = local_ocr.heuristic_parse("Recipe\n3 cups water\n3. Do a thing.\n")

    assert len(result.ingredients) == 1
    assert result.ingredients[0].name == "water"
    assert result.ingredients[0].quantity == 3.0
    assert result.steps == ["Do a thing."]


def test_heuristic_parse_cook_time_with_hours_and_minutes():
    result = local_ocr.heuristic_parse("Recipe\nCook Time: 1 hour 15 minutes\n")
    assert result.cook_time_minutes == 75


def test_heuristic_parse_cook_time_hours_only():
    result = local_ocr.heuristic_parse("Recipe\nCook time: 2 hours\n")
    assert result.cook_time_minutes == 120
