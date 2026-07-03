import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import settings
from app.db import build_engine, create_all
from app.main import create_app


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    test_engine = build_engine(None)
    create_all(test_engine)
    return test_engine


@pytest.fixture()
def session(engine):
    with Session(engine) as test_session:
        yield test_session


@pytest.fixture()
def client(engine):
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        yield test_client
