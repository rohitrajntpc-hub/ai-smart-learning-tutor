from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from pgvector.sqlalchemy import Vector

from app.core import rate_limit
from app.core.config import settings
from app.db.session import get_db
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def database(tmp_path, monkeypatch):
    db = create_engine(f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}")
    db.dialect.ischema_names = {**db.dialect.ischema_names, "VECTOR": Vector}

    @event.listens_for(db, "connect")
    def enforce_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    monkeypatch.setattr(settings, "jwt_secret", type(settings.jwt_secret)("t" * 48))
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "llm_backup_provider", "disabled")
    monkeypatch.setattr(rate_limit, "_hits", {})
    config = Config(str(BACKEND / "alembic.ini"))
    with db.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.check(config)
    yield db
    db.dispose()


@pytest.fixture
def client(database):
    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


