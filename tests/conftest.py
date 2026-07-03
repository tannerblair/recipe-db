import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import build_engine
from app.main import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    engine = build_engine(None)
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        yield test_client
