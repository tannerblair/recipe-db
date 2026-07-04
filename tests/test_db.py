from sqlalchemy import text
from sqlmodel import Session, select

from app.db import build_engine, create_all
from app.models import Recipe


def test_create_all_backfills_columns_on_a_pre_existing_table():
    engine = build_engine(None)

    # Simulate a deployment whose recipe table predates several later columns
    # (mirrors the real incident: create_all() never ALTERs an existing table).
    with engine.connect() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE recipe (
                    id INTEGER NOT NULL PRIMARY KEY,
                    cookbook_id INTEGER,
                    title VARCHAR NOT NULL,
                    servings INTEGER,
                    page_number INTEGER,
                    steps JSON,
                    source_photos JSON,
                    notes VARCHAR,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO recipe (id, title, steps, source_photos, created_at) "
                "VALUES (1, 'Old Recipe', '[]', '[]', '2024-01-01 00:00:00')"
            )
        )
        conn.commit()

    create_all(engine)  # should backfill missing columns, not touch existing data

    with Session(engine) as session:
        recipe = session.exec(select(Recipe).where(Recipe.id == 1)).first()
        assert recipe is not None
        assert recipe.title == "Old Recipe"
        assert recipe.overall_rating is None
        assert recipe.manual_position is None
        assert recipe.diets == []
