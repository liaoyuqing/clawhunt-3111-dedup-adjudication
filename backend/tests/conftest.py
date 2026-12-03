from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import app
from app.models import Base


def _make_engine():
    """Use a real database when TEST_DATABASE_URL is set (e.g. PostgreSQL 16),
    otherwise a throwaway in-memory SQLite database."""

    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return create_engine(url, future=True)
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )


@pytest.fixture()
def engine():
    eng = _make_engine()
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture()
def session(engine):
    Maker = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    db = Maker()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(session):
    def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
