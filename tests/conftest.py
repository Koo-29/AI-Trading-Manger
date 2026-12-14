"""Shared pytest fixtures for isolated async in-memory SQLite tests."""

from collections.abc import AsyncGenerator, Generator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.base import Base
from ai_trading_manager.db.session import get_db_session
from ai_trading_manager.main import create_app
from ai_trading_manager.services.economic_calendar import clear_economic_calendar_cache


@pytest.fixture(autouse=True)
def _isolate_test_settings(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Ensure local .env credentials never leak into offline pytest runs."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in (
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "GEMINI_API_KEY",
        "LLM_API_KEY",
        "TWELVEDATA_API_KEY",
        "TWELVE_DATA_API_KEY",
        "TWELVEDATA_BASE_URL",
        "ENABLE_NEWS_GROUNDING",
        "ECONOMIC_CALENDAR_ENABLED",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ECONOMIC_CALENDAR_ENABLED", "false")
    monkeypatch.setenv("ENABLE_NEWS_GROUNDING", "false")
    clear_economic_calendar_cache()
    get_settings.cache_clear()
    yield
    clear_economic_calendar_cache()
    get_settings.cache_clear()


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an isolated in-memory SQLite AsyncSession with fresh schema per test."""
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session

    await test_engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Yield an AsyncClient wired to FastAPI with overridden in-memory DB session."""
    application = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    application.dependency_overrides[get_db_session] = _override_get_db
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
