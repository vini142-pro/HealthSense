"""Shared pytest fixtures with isolated temporary SQLite database."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import Base, get_db
from app.main import app
from app.routers.emergency import reset_emergency_cooldowns
from app.services.voice_conversation import reset_voice_conversations
from app.utils.rate_limit import get_rate_limiter


@pytest.fixture()
def test_db(tmp_path: Path) -> Generator[sessionmaker[Session], None, None]:
    """Create a fresh SQLite database per test."""
    db_file = tmp_path / "test_healthsense.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(test_db: sessionmaker[Session], tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to isolated test DB, temp Chroma dir, and reset rate limiter."""
    from app.config import get_settings

    get_rate_limiter().reset()
    reset_emergency_cooldowns()
    reset_voice_conversations()
    settings = get_settings()
    monkeypatch.setattr(settings, "chroma_persist_dir", str(tmp_path / "chroma_test"))

    def override_get_db() -> Generator[Session, None, None]:
        db = test_db()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
