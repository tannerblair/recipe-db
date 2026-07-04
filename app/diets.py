DIET_TYPES = [
    ("vegetarian", "Vegetarian"),
    ("vegan", "Vegan"),
    ("gluten_free", "Gluten-Free"),
    ("dairy_free", "Dairy-Free"),
    ("nut_free", "Nut-Free"),
]

DIET_LABELS = dict(DIET_TYPES)
DIET_SLUGS = {slug for slug, _ in DIET_TYPES}
