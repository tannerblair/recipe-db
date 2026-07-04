import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import Engine

from . import db, models  # noqa: F401 -- models import registers tables on SQLModel.metadata
from .config import settings
from .diets import DIET_LABELS
from .icons import icon_svg
from .routers import cookbooks, recipes, settings as settings_router, shopping
from .units import format_quantity

BASE_DIR = Path(__file__).resolve().parent
PHOTO_NAME_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg$"
)


def photo_url(relative_path: str) -> str:
    return f"/photos/{Path(relative_path).name}"


def cover_hue(title: str) -> int:
    return (sum(ord(c) for c in title) * 37) % 360


def format_quantity_display(q: float | None, unit: str | None) -> str:
    if q is None:
        return ""
    return format_quantity(q, unit)


def format_cook_time(minutes: int | None) -> str:
    if minutes is None:
        return ""
    if minutes < 60:
        return f"{minutes} min"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins}m" if mins else f"{hours}h"


EFFORT_LABELS = {1: "Low", 2: "Medium-Low", 3: "Medium", 4: "Medium-High", 5: "High"}


def effort_label(value: int | None) -> str:
    return EFFORT_LABELS.get(value, "") if value else ""


def star_display(value: int | None) -> str:
    if not value:
        return ""
    return "★" * value + "☆" * (5 - value)


def diet_label(slug: str) -> str:
    return DIET_LABELS.get(slug, slug)


def create_app(*, engine: Engine | None = None) -> FastAPI:
    app_engine = engine or db.build_engine(settings.data_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.create_all(app.state.engine)
        if not settings.api_key_present:
            print("WARNING: ANTHROPIC_API_KEY is not set; scanning will fail.")
        yield

    app = FastAPI(title="Recipe DB", lifespan=lifespan)
    app.state.engine = app_engine
    app.state.templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    app.state.templates.env.globals["photo_url"] = photo_url
    app.state.templates.env.globals["cover_hue"] = cover_hue
    app.state.templates.env.globals["format_quantity"] = format_quantity_display
    app.state.templates.env.globals["format_cook_time"] = format_cook_time
    app.state.templates.env.globals["effort_label"] = effort_label
    app.state.templates.env.globals["star_display"] = star_display
    app.state.templates.env.globals["diet_label"] = diet_label
    app.state.templates.env.globals["icon"] = icon_svg

    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    app.include_router(cookbooks.router)
    app.include_router(recipes.router)
    app.include_router(shopping.router)
    app.include_router(settings_router.router)

    @app.get("/healthz")
    def healthz() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/photos/{name}")
    def get_photo(name: str) -> FileResponse:
        if not PHOTO_NAME_RE.fullmatch(name):
            raise HTTPException(status_code=404)
        path = settings.data_dir / "photos" / name
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path)

    return app


app = create_app()
