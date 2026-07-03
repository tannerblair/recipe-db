from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import Engine

from . import db
from .config import settings
from .routers import cookbooks, recipes, shopping

BASE_DIR = Path(__file__).resolve().parent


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

    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    app.include_router(cookbooks.router)
    app.include_router(recipes.router)
    app.include_router(shopping.router)

    @app.get("/healthz")
    def healthz() -> dict[str, bool]:
        return {"ok": True}

    return app


app = create_app()
