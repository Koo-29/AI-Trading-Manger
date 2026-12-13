"""FastAPI v1 endpoints feeding the XAU/USD Command Center frontend."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.agents.orchestrator import AgentOrchestrator
from ai_trading_manager.agents.scheduler import WorkflowScheduler
from ai_trading_manager.db.session import async_session_factory, get_db_session
from ai_trading_manager.schemas.agents import (
    DailyReviewRequest,
    DailyReviewResponse,
    PremarketRunRequest,
    PremarketRunResponse,
    RedTeamReviewDTO,
)
from ai_trading_manager.schemas.dashboard import (
    BotNotifyRequest,
    BotNotifyResponse,
    EngineMetricsResponse,
    LessonRuleResponse,
    PerformanceSummaryResponse,
    PlaybookTodayResponse,
)
from ai_trading_manager.schemas.market import EngineRefreshResponse
from ai_trading_manager.schemas.scheduler import SchedulerStatusResponse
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


@router.get("/playbooks/{playbook_id}/reviews", response_model=list[RedTeamReviewDTO])
async def list_playbook_reviews(
    playbook_id: int,
    session: DbSession,
) -> list[RedTeamReviewDTO]:
    """Return Red Team adversarial audit rounds for a DailyPlaybook."""
    service = DashboardService(session)
    return await service.list_red_team_reviews(playbook_id)


@router.post("/agents/run-premarket", response_model=PremarketRunResponse)
async def run_premarket_agents(
    payload: PremarketRunRequest,
    session: DbSession,
) -> PremarketRunResponse:
    """Execute 24h pre-market pipeline: Engine -> Analysts -> Strategist<->RedTeam -> Risk."""
    orchestrator = AgentOrchestrator(session)
    return await orchestrator.run_premarket_pipeline(payload)


@router.post("/agents/run-review", response_model=DailyReviewResponse)
async def run_daily_review_agent(
    payload: DailyReviewRequest,
    session: DbSession,
) -> DailyReviewResponse:
    """Execute next-day Reviewer post-mortem and persist new Lessons Learned rules."""
    orchestrator = AgentOrchestrator(session)
    return await orchestrator.run_daily_review(payload)


@router.get("/scheduler/status", response_model=SchedulerStatusResponse)
async def get_scheduler_status(request: Request) -> SchedulerStatusResponse:
    """Return 24-hour workflow scheduler heartbeat, next windows, and watcher state."""
    scheduler: WorkflowScheduler | None = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        scheduler = WorkflowScheduler(session_factory=async_session_factory, enabled=False)
    return scheduler.get_status()


@router.get(
    "/analytics/performance",
    response_model=PerformanceSummaryResponse,
    response_model_by_alias=True,
)
async def get_performance_analytics(session: DbSession) -> PerformanceSummaryResponse:
    """Return deterministic Manager win-rate, Net R, Avg Win R, and equity curve summary."""
    service = DashboardService(session)
    return await service.get_performance_analytics()
