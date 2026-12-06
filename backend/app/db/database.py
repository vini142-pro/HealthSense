"""SQLAlchemy engine and session management (SQLite MVP, PostgreSQL-compatible)."""

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _ensure_sqlite_columns() -> None:
    """Safely add nullable columns to pre-existing SQLite tables without data loss."""
    if not settings.database_url.startswith("sqlite"):
        return

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    migrations = {
        "users": [("doctor_id", "VARCHAR(64)")],
        "triage_sessions": [("user_id", "VARCHAR(64)")],
        "family_profiles": [("owner_user_id", "VARCHAR(64)")],
        "otp_challenges": [("full_name", "VARCHAR(120)")],
    }
    with engine.begin() as conn:
        for table_name, columns in migrations.items():
            if table_name not in existing_tables:
                continue
            current_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_type in columns:
                if col_name not in current_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


def init_db() -> None:
    """Create database tables if they do not exist, apply migrations, and seed demo doctors."""
    from app.db import models  # noqa: F401
    from app.services.doctor_seed import ensure_demo_doctors_seeded

    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
    with SessionLocal() as db:
        ensure_demo_doctors_seeded(db)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
