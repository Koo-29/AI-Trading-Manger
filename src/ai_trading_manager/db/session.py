"""Async SQLAlchemy 2.0 engine and FastAPI session dependency."""

from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ai_trading_manager.core.config import get_settings


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Ensure local SQLite parent directory exists for file-backed URLs."""
    prefix = "sqlite+aiosqlite:///"
    if database_url.startswith(prefix):
        raw_path = database_url[len(prefix) :]
        if raw_path and raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def create_engine_from_url(database_url: str) -> AsyncEngine:
    """Build an async SQLAlchemy engine for SQLite or PostgreSQL."""
    _ensure_sqlite_parent_dir(database_url)
    return create_async_engine(database_url, echo=False, future=True)


_settings = get_settings()
engine: AsyncEngine = create_engine_from_url(_settings.database_url)
async_session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for FastAPI dependency injection."""
    async with async_session_factory() as session:
        yield session
