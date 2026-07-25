from pathlib import Path
from typing import Iterator

from fastapi import Request
from sqlalchemy import Engine, event, text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

# Columns added to `recipe` after its original table was already created in some
# deployment's database. SQLModel.metadata.create_all() only creates missing
# *tables*, never adds columns to a table that already exists, so a long-running
# deployment's schema silently falls behind the model. This keeps it in sync.
RECIPE_COLUMNS_ADDED_AFTER_INITIAL_RELEASE = {
    "cook_time_minutes": "INTEGER",
    "overall_rating": "INTEGER",
    "taste_rating": "INTEGER",
    "effort_rating": "INTEGER",
    "thumbnail": "TEXT",
    "manual_position": "INTEGER",
    "diets": "JSON DEFAULT '[]'",
    "cooked": "BOOLEAN DEFAULT 0",
}


def build_engine(data_dir: Path | None) -> Engine:
    if data_dir is None:
        return create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "app.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_wal(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    return engine


def create_all(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    _ensure_recipe_columns(engine)


def _ensure_recipe_columns(engine: Engine) -> None:
    with engine.connect() as conn:
        existing = {row[1] for row in conn.execute(text("PRAGMA table_info(recipe)"))}
        if not existing:
            return  # table doesn't exist yet; create_all() just made it with every column
        for column, sql_type in RECIPE_COLUMNS_ADDED_AFTER_INITIAL_RELEASE.items():
            if column in existing:
                continue
            conn.execute(text(f"ALTER TABLE recipe ADD COLUMN {column} {sql_type}"))
        conn.commit()


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session
