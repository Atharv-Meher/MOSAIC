"""Database session engine, initialization, and repository helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from mosaic_core.config import Settings
from mosaic_core.persistence.models import Base, UserRow


def create_db_engine(database_url: str) -> Engine:
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    engine = create_engine(database_url, connect_args=connect_args, future=True, pool_pre_ping=True)

    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: Any, _: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def init_db(engine: Engine, settings: Settings) -> sessionmaker[Session]:
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    # Ensure demo user exists if demo mode enabled
    with SessionLocal() as db:
        ensure_user_exists(db, UUID(settings.demo_user_id), email="demo@mosaic.local")
        db.commit()
    return SessionLocal


def ensure_user_exists(db: Session, user_id: UUID, email: str | None = None) -> UserRow:
    uid = str(user_id)
    row = db.get(UserRow, uid)
    if row is None:
        row = UserRow(
            id=uid,
            email=email or f"user-{uid[:8]}@mosaic.local",
            created_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.flush()
    return row


def check_db_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
