import re
from fractions import Fraction

DIMENSIONS: dict[str, dict[str, float]] = {
    "volume": {
        "tsp": 4.929,
        "tbsp": 14.787,
        "cup": 236.588,
        "fl oz": 29.574,
        "pint": 473.176,
        "quart": 946.353,
        "l": 1000.0,
        "ml": 1.0,
    },
    "mass": {
        "g": 1.0,
        "kg": 1000.0,
        "oz": 28.35,
        "lb": 453.592,
    },
}

METRIC_UNITS = {"g", "kg", "ml", "l"}

_EXTRA_ALIASES = {
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "t": "tbsp",
    "cups": "cup",
    "c": "cup",
    "gram": "g",
    "grams": "g",
    "kilogram": "kg",
    "kilograms": "kg",
    "ounce": "oz",
    "ounces": "oz",
    "pound": "lb",
    "pounds": "lb",
    "lbs": "lb",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    "milliliter": "ml",
    "milliliters": "ml",
}


def _build_alias_table() -> dict[str, tuple[str, str, float]]:
    table: dict[str, tuple[str, str, float]] = {}
    for dimension, units in DIMENSIONS.items():
        for canonical, factor in units.items():
            table[canonical] = (canonical, dimension, factor)
    for alias, canonical in _EXTRA_ALIASES.items():
        table[alias] = table[canonical]
    return table


_ALIAS_TABLE = _build_alias_table()


def normalize_unit(s: str | None) -> tuple[str, str, float] | None:
    """Look up a canonical unit name, dimension, and ml/g conversion factor.

    Returns None for None/empty input or any string outside the known
    volume/mass tables -- those are count-type units, merged by exact string
    match at the shopping-list layer instead of numeric conversion.
    """
    if not s:
        return None
    lowered = re.sub(r"\s+", " ", s.strip().lower())
    return _ALIAS_TABLE.get(lowered)


def _format_metric(q: float) -> str:
    rounded = round(q, 1)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.1f}".rstrip("0").rstrip(".")


def _format_fraction(q: float) -> str:
    eighths = round(q * 8)
    whole, remainder = divmod(eighths, 8)
    if remainder == 0:
        return str(whole)
    frac = Fraction(remainder, 8)
    frac_str = f"{frac.numerator}/{frac.denominator}"
    if whole == 0:
        return frac_str
    return f"{whole} {frac_str}"


def format_quantity(q: float, unit: str | None) -> str:
    normalized = normalize_unit(unit)
    is_metric = normalized is not None and normalized[0] in METRIC_UNITS
    if is_metric:
        return _format_metric(q)
    return _format_fraction(q)
