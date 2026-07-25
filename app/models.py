from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Cookbook(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    author: Optional[str] = None
    cover_image: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class Recipe(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    cookbook_id: Optional[int] = Field(default=None, foreign_key="cookbook.id")
    title: str
    servings: Optional[int] = None
    page_number: Optional[int] = None
    cook_time_minutes: Optional[int] = None
    overall_rating: Optional[int] = None
    taste_rating: Optional[int] = None
    effort_rating: Optional[int] = None
    thumbnail: Optional[str] = None
    manual_position: Optional[int] = None
    diets: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    steps: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    source_photos: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    notes: Optional[str] = None
    cooked: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class IngredientLine(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    position: int
    quantity: Optional[float] = None
    unit: Optional[str] = None
    name: str
    note: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class Tag(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    created_at: datetime = Field(default_factory=utcnow)


class RecipeTag(SQLModel, table=True):
    recipe_id: int = Field(foreign_key="recipe.id", primary_key=True)
    tag_id: int = Field(foreign_key="tag.id", primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)


class ShoppingListItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    normalized_name: str
    quantity: Optional[float] = None
    unit: Optional[str] = None
    checked: bool = Field(default=False)
    source: str
    created_at: datetime = Field(default_factory=utcnow)
