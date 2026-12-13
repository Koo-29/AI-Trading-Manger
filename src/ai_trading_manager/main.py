"""FastAPI application entrypoint for AI Trading Manager."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.agents.scheduler import WorkflowScheduler
from ai_trading_manager.api.v1.dashboard import router as dashboard_router
from ai_trading_manager.core.config import get_settings
from ai_trading_manager.db.base import Base
from ai_trading_manager.db.models import (  # noqa: F401
    AgentAnalysisReport,
    DailyPlaybook,
    LessonLearnedRule,
    MarketPulseSnapshot,
    RedTeamReview,
    TriggerEvent,
)
from ai_trading_manager.db.session import async_session_factory, engine, get_db_session
from ai_trading_manager.schemas.dashboard import HealthResponse


@asynccontextmanager
async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
    """Ensure local schema tables exist on startup and manage 24h scheduler lifecycle."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    scheduler: WorkflowScheduler | None = getattr(app_instance.state, "scheduler", None)
    if scheduler is not None and scheduler.enabled:
        await scheduler.start()

    try:
        yield
    finally:
        if scheduler is not None:
            await scheduler.stop()


def create_app(enable_scheduler: bool | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    scheduler_enabled = (
        enable_scheduler
        if enable_scheduler is not None
        else (False if "PYTEST_CURRENT_TEST" in os.environ else settings.enable_scheduler)
    )
    application.state.scheduler = WorkflowScheduler(
        session_factory=async_session_factory,
        settings=settings,
        enabled=scheduler_enabled,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(dashboard_router)

    @application.get("/health", response_model=HealthResponse, tags=["health"])
    async def health_check(
        session: Annotated[AsyncSession, Depends(get_db_session)],
    ) -> HealthResponse:
        await session.execute(text("SELECT 1"))
        return HealthResponse(status="ok", database="connected")

    return application


app = create_app()
