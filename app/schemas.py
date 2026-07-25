from pydantic import BaseModel


class ParsedIngredient(BaseModel):
    quantity: float | None = None
    unit: str | None = None
    name: str
    note: str | None = None


class ParsedDiet(BaseModel):
    diet: str
    modified: bool = False


class ParsedRecipe(BaseModel):
    title: str
    servings: int | None = None
    page_number: int | None = None
    cook_time_minutes: int | None = None
    ingredients: list[ParsedIngredient]
    steps: list[str]
    notes: str | None = None
    suggested_tags: list[str]
    diets: list[ParsedDiet] = []
