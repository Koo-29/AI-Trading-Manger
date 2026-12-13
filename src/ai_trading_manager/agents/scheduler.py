"""Pure-asyncio 24-hour background workflow scheduler for AI Trading Manager."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.agents.orchestrator import AgentOrchestrator
from ai_trading_manager.bot.notifier import TelegramNotifier
from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.models.enums import PlaybookStatus
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.engine.risk_engine import format_decimal_4
from ai_trading_manager.engine.trigger_engine import is_spot_gold_weekend_closed
from ai_trading_manager.schemas.agents import DailyReviewRequest, PremarketRunRequest
from ai_trading_manager.schemas.dashboard import BotNotifyRequest
from ai_trading_manager.schemas.market import OHLCVBar
from ai_trading_manager.schemas.scheduler import SchedulerStatusResponse
from ai_trading_manager.schemas.trigger import TriggerEvaluateRequest, TriggerEvaluateResponse
from ai_trading_manager.services.dashboard_service import DashboardService
from ai_trading_manager.services.economic_calendar import EconomicCalendarClient
from ai_trading_manager.services.market_feed import MarketFeedClient

logger = logging.getLogger(__name__)

_FALLBACK_UTC_PLUS_8 = timezone(timedelta(hours=8))
_DEFAULT_INVALIDATION = Decimal("2718.5000")
_DEFAULT_MAX_SIZE = Decimal("41.0677")


def _resolve_timezone(tz_name: str) -> tzinfo:
    """Resolve IANA timezone safely, falling back to UTC+8 if tzdata is absent."""
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        logger.warning(
            "IANA timezone '%s' not found in system tzdata; falling back to UTC+08:00.",
            tz_name,
        )
        return _FALLBACK_UTC_PLUS_8


def normalize_utc(dt: datetime) -> datetime:
    """Normalize naive SQLite timestamps or offset-aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_next_window_utc(now_utc: datetime, hour: int, minute: int, tz: tzinfo) -> datetime:
    """Compute the next occurrence of local (hour, minute) strictly after now_utc."""
    utc_now = normalize_utc(now_utc)
    local_now = utc_now.astimezone(tz)
    candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= local_now:
        candidate = candidate + timedelta(days=1)
    return candidate.astimezone(UTC)


class WorkflowScheduler:
    """Asynchronous 24-hour loop orchestrating Review (04:43), Premarket (05:00),
    Briefing (08:00), and silent 24/7 deterministic trigger polling.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings | None = None,
        enabled: bool = True,
        notifier: TelegramNotifier | None = None,
        market_feed: MarketFeedClient | None = None,
        llm_client: GeminiStructuredClient | None = None,
        calendar_client: EconomicCalendarClient | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._enabled = enabled
        self._notifier = notifier
        self._market_feed = market_feed
        self._llm_client = llm_client
        self._calendar = calendar_client or EconomicCalendarClient(settings=self._settings)
        self._tz = _resolve_timezone(self._settings.workflow_timezone)

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._watcher_active = False

        self._last_review_at_utc: datetime | None = None
        self._last_premarket_at_utc: datetime | None = None
        self._last_briefing_at_utc: datetime | None = None
        self._last_trigger_poll_at_utc: datetime | None = None
        self._last_error: str | None = None

        self._last_review_date: date | None = None
        self._last_premarket_date: date | None = None
        self._last_briefing_date: date | None = None

    @property
    def enabled(self) -> bool:
        """Return whether the background scheduler is enabled."""
        return self._enabled

    @property
    def running(self) -> bool:
        """Return whether the background asyncio loop task is currently active."""
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        """Start the background loop task if enabled and not already running."""
        if not self._enabled or self.running:
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(
            self._run_loop(),
            name="ai-trading-manager-24h-scheduler",
        )

    async def stop(self) -> None:
        """Cancel and await the background loop task cleanly without leaking tasks."""
        self._stop_event.set()
        task = self._task
        self._task = None
        if task is None:
            return
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def run_review_job(self, now_utc: datetime | None = None) -> bool:
        """Execute the 04:43 post-mortem Reviewer agent and persist Lessons Learned."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        async with self._session_factory() as session:
            repo = WorkflowRepository(session)
            latest_playbook = await repo.get_latest_playbook("XAUUSD")
            anchor_price = (
                latest_playbook.spot_price if latest_playbook is not None else Decimal("2742.8500")
            )
            actual_open = anchor_price
            actual_high = anchor_price
            actual_low = anchor_price
            actual_close = anchor_price

            feed = self._market_feed or MarketFeedClient()
            intraday_bars: list[OHLCVBar] = []
            try:
                bundle = await feed.fetch_market_bundle(fallback_anchor_gold=anchor_price)
                xau_series = bundle.daily_assets.get("XAUUSD")
                if xau_series is not None and xau_series.bars:
                    latest_bar = xau_series.bars[-1]
                    actual_open = latest_bar.open
                    actual_high = latest_bar.high
                    actual_low = latest_bar.low
                    actual_close = latest_bar.close
                intraday_bars = bundle.gold_15m_bars or bundle.gold_1h_bars
            except Exception:
                logger.warning(
                    "Review job market feed failed; falling back to persisted playbook spot price."
                )

            orchestrator = AgentOrchestrator(
                session,
                settings=self._settings,
                llm_client=self._llm_client,
                notifier=self._notifier,
                calendar_client=self._calendar,
            )
            await orchestrator.run_daily_review(
                DailyReviewRequest(
                    playbook_id=latest_playbook.id if latest_playbook is not None else None,
                    actual_open=actual_open,
                    actual_high=actual_high,
                    actual_low=actual_low,
                    actual_close=actual_close,
                    notes="Scheduled 04:43 post-market automated review.",
                ),
                intraday_bars=intraday_bars,
            )
        self._last_review_at_utc = now
        self._last_error = None
        return True

    async def run_premarket_job(self, now_utc: datetime | None = None) -> bool:
        """Execute the 05:00 pre-market pipeline and transition playbook to WATCHING."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        async with self._session_factory() as session:
            orchestrator = AgentOrchestrator(
                session,
                settings=self._settings,
                llm_client=self._llm_client,
                notifier=self._notifier,
                calendar_client=self._calendar,
            )
            await orchestrator.run_premarket_pipeline(
                PremarketRunRequest(
                    max_red_team_rounds=min(self._settings.max_red_team_rounds, 2),
                    dispatch_telegram=False,
                    use_live_feed=True,
                )
            )
        self._last_premarket_at_utc = now
        self._watcher_active = True
        self._last_error = None
        return True

    async def run_morning_briefing_job(self, now_utc: datetime | None = None) -> bool:
        """Dispatch the 08:00 morning Telegram briefing with DB idempotency guard."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        local_today = now.astimezone(self._tz).date()

        async with self._session_factory() as session:
            repo = WorkflowRepository(session)
            playbook = await repo.get_latest_playbook("XAUUSD")
            if playbook is None:
                return False

            if playbook.briefing_sent_at is not None:
                sent_utc = normalize_utc(playbook.briefing_sent_at)
                if sent_utc.astimezone(self._tz).date() == local_today:
                    self._last_briefing_at_utc = sent_utc
                    return False

            inv = format_decimal_4(playbook.invalidation_level or _DEFAULT_INVALIDATION)
            max_size = format_decimal_4(playbook.max_position_size or _DEFAULT_MAX_SIZE)
            notify_req = BotNotifyRequest(
                playbook_id=playbook.id,
                symbol="XAU/USD" if playbook.symbol == "XAUUSD" else playbook.symbol,
                status=playbook.status.value,
                invalidation_level=inv,
                max_position_size=max_size,
            )
            service = DashboardService(
                session,
                settings=self._settings,
                calendar_client=self._calendar,
            )
            res = await service.dispatch_bot_notification(notify_req, notifier=self._notifier)

            if res.dispatched or res.mode == "dry_run":
                if playbook.briefing_sent_at is None or (
                    normalize_utc(playbook.briefing_sent_at).astimezone(self._tz).date()
                    != local_today
                ):
                    await repo.mark_briefing_sent(playbook, now)
                self._last_briefing_at_utc = now
                self._last_error = None
                return True

            self._last_error = res.message
            return False

    async def run_trigger_poll_cycle(
        self, now_utc: datetime | None = None
    ) -> TriggerEvaluateResponse | None:
        """Poll spot price + DXY and run deterministic trigger watcher when active."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        if is_spot_gold_weekend_closed(now, self._tz):
            self._watcher_active = False
            self._last_trigger_poll_at_utc = now
            self._last_error = None
            logger.debug("Spot XAU/USD weekend market closure active; skipping trigger poll.")
            return None

        async with self._session_factory() as session:
            repo = WorkflowRepository(session)
            playbook = await repo.get_latest_playbook("XAUUSD")
            if playbook is None or playbook.status not in {
                PlaybookStatus.WATCHING,
                PlaybookStatus.TRIGGERED,
            }:
                self._watcher_active = False
                return None

            self._watcher_active = True
            spot = playbook.spot_price
            dxy: Decimal | None = None
            feed = self._market_feed or MarketFeedClient()
            try:
                spot, dxy = await feed.fetch_spot_and_dxy(fallback_anchor_gold=playbook.spot_price)
            except Exception:
                logger.warning(
                    "Trigger poll market feed failed; falling back to persisted spot price."
                )

            service = DashboardService(
                session,
                settings=self._settings,
                calendar_client=self._calendar,
            )
            eval_res = await service.evaluate_triggers(
                TriggerEvaluateRequest(
                    current_price=spot,
                    dxy_price=dxy,
                    dispatch_telegram=True,
                    respect_weekend_closure=True,
                    evaluated_at_utc=now,
                ),
                notifier=self._notifier,
            )

        self._last_trigger_poll_at_utc = now
        self._last_error = None
        return eval_res

    async def tick_once(self, now_utc: datetime | None = None) -> list[str]:
        """Run one scheduler evaluation tick against scheduled windows and poll cadence."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        local_now = now.astimezone(self._tz)
        local_date = local_now.date()
        hm = (local_now.hour, local_now.minute)
        executed: list[str] = []

        if (4, 43) <= hm < (4, 53) and self._last_review_date != local_date:
            await self.run_review_job(now)
            self._last_review_date = local_date
            executed.append("review")

        if (5, 0) <= hm < (5, 10) and self._last_premarket_date != local_date:
            await self.run_premarket_job(now)
            self._last_premarket_date = local_date
            executed.append("premarket")

        if (8, 0) <= hm < (8, 10) and self._last_briefing_date != local_date:
            await self.run_morning_briefing_job(now)
            self._last_briefing_date = local_date
            executed.append("briefing")

        poll_due = (
            self._last_trigger_poll_at_utc is None
            or (now - self._last_trigger_poll_at_utc).total_seconds()
            >= self._settings.scheduler_poll_interval_seconds
        )
        if poll_due:
            await self.run_trigger_poll_cycle(now)
            executed.append("trigger_poll")

        return executed

    async def _run_loop(self) -> None:
        """Continuously run scheduler ticks until stop event is signaled."""
        while not self._stop_event.is_set():
            try:
                await self.tick_once(datetime.now(UTC))
            except Exception as exc:
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("24-hour workflow scheduler tick failed")

            with suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self._settings.scheduler_tick_interval_seconds,
                )

    def get_status(self, now_utc: datetime | None = None) -> SchedulerStatusResponse:
        """Compute upcoming window timestamps and heartbeat metadata for API consumers."""
        now = normalize_utc(now_utc or datetime.now(UTC))
        next_review = compute_next_window_utc(now, 4, 43, self._tz)
        next_premarket = compute_next_window_utc(now, 5, 0, self._tz)
        next_briefing = compute_next_window_utc(now, 8, 0, self._tz)

        windows: list[tuple[datetime, str]] = [
            (next_review, "04:43 Review"),
            (next_premarket, "05:00 Premarket"),
            (next_briefing, "08:00 Briefing"),
        ]
        _, next_run_label = min(windows, key=lambda item: item[0])

        if self._last_trigger_poll_at_utc is not None:
            local_poll = normalize_utc(self._last_trigger_poll_at_utc).astimezone(self._tz)
            last_poll_display = local_poll.strftime("%H:%M:%S")
        else:
            last_poll_display = "Pending"

        return SchedulerStatusResponse(
            enabled=self._enabled,
            running=self.running,
            timezone=self._settings.workflow_timezone,
            poll_interval_seconds=self._settings.scheduler_poll_interval_seconds,
            watcher_active=self._watcher_active,
            next_review_run_utc=next_review,
            next_premarket_run_utc=next_premarket,
            next_briefing_run_utc=next_briefing,
            next_run_label=next_run_label,
            last_review_at_utc=self._last_review_at_utc,
            last_premarket_at_utc=self._last_premarket_at_utc,
            last_briefing_at_utc=self._last_briefing_at_utc,
            last_trigger_poll_at_utc=self._last_trigger_poll_at_utc,
            last_poll_display=last_poll_display,
            last_error=self._last_error,
        )
