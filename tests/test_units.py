import pytest

from app.units import format_quantity, normalize_unit


@pytest.mark.parametrize(
    "raw, canonical, dimension",
    [
        ("tsp", "tsp", "volume"),
        ("Tablespoons", "tbsp", "volume"),
        ("T", "tbsp", "volume"),
        ("cup", "cup", "volume"),
        ("Cups", "cup", "volume"),
        ("fl oz", "fl oz", "volume"),
        ("pint", "pint", "volume"),
        ("quart", "quart", "volume"),
        ("Liters", "l", "volume"),
        ("ml", "ml", "volume"),
        ("Gram", "g", "mass"),
        ("kilograms", "kg", "mass"),
        ("oz", "oz", "mass"),
        ("Pounds", "lb", "mass"),
        ("lbs", "lb", "mass"),
    ],
)
def test_normalize_unit_aliases(raw, canonical, dimension):
    result = normalize_unit(raw)
    assert result is not None
    assert result[0] == canonical
    assert result[1] == dimension


@pytest.mark.parametrize("raw", [None, "", "  ", "clove", "can", "slice", "bunch", "xyz"])
def test_normalize_unit_unknown_returns_none(raw):
    assert normalize_unit(raw) is None


def test_normalize_unit_extra_whitespace_collapses():
    result = normalize_unit("  Tablespoons  ")
    assert result is not None
    assert result[0] == "tbsp"


@pytest.mark.parametrize(
    "q, unit, expected",
    [
        (0.75, "cup", "3/4"),
        (1.5, "cup", "1 1/2"),
        (2.0, "cup", "2"),
        (2.125, "cup", "2 1/8"),
        (0.125, "tbsp", "1/8"),
        (1.0, "clove", "1"),
        (1.5, None, "1 1/2"),
    ],
)
def test_format_quantity_fraction(q, unit, expected):
    assert format_quantity(q, unit) == expected


@pytest.mark.parametrize(
    "q, unit, expected",
    [
        (1500, "g", "1500"),
        (250.567, "g", "250.6"),
        (250.0, "kg", "250"),
        (1.0, "ml", "1"),
        (2.5, "l", "2.5"),
    ],
)
def test_format_quantity_metric(q, unit, expected):
    assert format_quantity(q, unit) == expected
