"""FastAPI v1 endpoints feeding the XAU/USD Command Center frontend."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.db.session import get_db_session
from ai_trading_manager.schemas.dashboard import (
    BotNotifyRequest,
    BotNotifyResponse,
    EngineMetricsResponse,
    LessonRuleResponse,
    PlaybookTodayResponse,
)
from ai_trading_manager.schemas.market import EngineRefreshResponse
from ai_trading_manager.schemas.trigger import (
    TriggerEvaluateRequest,
    TriggerEvaluateResponse,
    TriggerEventDTO,
)
from ai_trading_manager.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/v1", tags=["dashboard"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get("/engine/metrics", response_model=EngineMetricsResponse, response_model_by_alias=True)
async def get_engine_metrics(session: DbSession) -> EngineMetricsResponse:
    """Return deterministic Decimal risk metrics, cross-asset pulse, and chart signals."""
    service = DashboardService(session)
    return await service.get_engine_metrics()


@router.post("/engine/refresh", response_model=EngineRefreshResponse)
async def refresh_engine_metrics(session: DbSession) -> EngineRefreshResponse:
    """Fetch live cross-asset quotes & Gold bars, recompute indicators/risk, and persist."""
    service = DashboardService(session)
    return await service.refresh_engine()


@router.get("/playbooks/today", response_model=PlaybookTodayResponse, response_model_by_alias=True)
async def get_playbook_today(session: DbSession) -> PlaybookTodayResponse:
    """Return today's persisted DailyPlaybook with locked risk limits and node JSON payloads."""
    service = DashboardService(session)
    return await service.get_playbook_today()


@router.post("/bot/notify", response_model=BotNotifyResponse)
async def notify_telegram_bot(
    payload: BotNotifyRequest,
    session: DbSession,
) -> BotNotifyResponse:
    """Validate and dispatch today's playbook notification to Telegram Bot."""
    service = DashboardService(session)
    return await service.dispatch_bot_notification(payload)


@router.get("/lessons", response_model=list[LessonRuleResponse])
async def list_lessons(session: DbSession) -> list[LessonRuleResponse]:
    """Return active post-mortem Lessons Learned rules."""
    service = DashboardService(session)
    return await service.list_lessons()


@router.post("/triggers/evaluate", response_model=TriggerEvaluateResponse)
async def evaluate_triggers(
    payload: TriggerEvaluateRequest,
    session: DbSession,
) -> TriggerEvaluateResponse:
    """Evaluate 24/7 deterministic Scenario A/B/C & Hedge rules (silent when unmet)."""
    service = DashboardService(session)
    return await service.evaluate_triggers(payload)


@router.get("/playbooks/{playbook_id}/triggers", response_model=list[TriggerEventDTO])
async def list_playbook_triggers(
    playbook_id: int,
    session: DbSession,
) -> list[TriggerEventDTO]:
    """Return persisted 24/7 TriggerEvent records for a DailyPlaybook."""
    service = DashboardService(session)
    return await service.list_trigger_events(playbook_id)
