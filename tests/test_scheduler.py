"""Offline unit & lifespan integration tests for 24-hour WorkflowScheduler."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ai_trading_manager import main as main_module
from ai_trading_manager.agents.scheduler import WorkflowScheduler
from ai_trading_manager.bot.notifier import TelegramDispatchResult, TelegramNotifier
from ai_trading_manager.core.config import Settings
from ai_trading_manager.db.base import Base
from ai_trading_manager.db.models.enums import PlaybookStatus
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.db.session import get_db_session
from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    calculate_risk_calibration,
)
from ai_trading_manager.schemas.market import MarketFeedBundle
from ai_trading_manager.services.market_feed import MarketFeedClient, build_fallback_bundle


class RecordingNotifier(TelegramNotifier):
    """Fake TelegramNotifier capturing outbound messages offline."""

    def __init__(self, *, succeed: bool = True, mode: str = "telegram") -> None:
        super().__init__(bot_token="fake-token", chat_id="123456")
        self.messages: list[str] = []
        self._succeed = succeed
        self._mode = mode

    async def send_message(self, text: str) -> TelegramDispatchResult:
        self.messages.append(text)
        return TelegramDispatchResult(
            dispatched=self._succeed,
            mode="telegram" if self._mode == "telegram" else "dry_run",
            detail="Recorded by test notifier",
            sent_at_utc=datetime.now(UTC),
        )


class StubMarketFeedClient(MarketFeedClient):
    """Deterministic offline MarketFeedClient returning fixed Decimal bundles."""

    def __init__(self, spot_price: Decimal, dxy_price: Decimal = Decimal("104.8800")) -> None:
        super().__init__()
        self.spot_price = spot_price
        self.dxy_price = dxy_price
        self.fetch_calls = 0

    async def fetch_market_bundle(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> MarketFeedBundle:
        self.fetch_calls += 1
        bundle = build_fallback_bundle(
            reason="Test stub market bundle",
            anchor_gold_price=self.spot_price,
        )
        bundle.daily_assets["XAUUSD"] = bundle.daily_assets["XAUUSD"].model_copy(
            update={"latest_price": self.spot_price}
        )
        bundle.daily_assets["DXY"] = bundle.daily_assets["DXY"].model_copy(
            update={"latest_price": self.dxy_price}
        )
        return bundle

    async def fetch_spot_and_dxy(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> tuple[Decimal, Decimal | None]:
        self.fetch_calls += 1
        return self.spot_price, self.dxy_price


async def _make_isolated_db() -> tuple[async_sessionmaker[AsyncSession], AsyncEngine]:
    """Create an isolated in-memory SQLite engine & session factory."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return factory, engine


@pytest.mark.asyncio
async def test_morning_briefing_idempotency_guard() -> None:
    """08:00 briefing must send once per day and persist briefing_sent_at across restarts."""
    factory, engine = await _make_isolated_db()
    try:
        settings = Settings(database_url="sqlite+aiosqlite:///:memory:", workflow_timezone="UTC")
        notifier = RecordingNotifier(succeed=True, mode="telegram")
        now_utc = datetime(2026, 12, 13, 8, 1, tzinfo=UTC)

        async with factory() as session:
            repo = WorkflowRepository(session)
            risk = calculate_risk_calibration(
                RiskCalibrationInput(
                    account_balance=settings.default_account_balance,
                    risk_pct=settings.default_risk_pct,
                    planned_entry=Decimal("2742.8500"),
                    candidate_invalidation=Decimal("2718.5000"),
                    atr_14=Decimal("18.4500"),
                    atr_multiplier=settings.default_atr_multiplier,
                )
            )
            await repo.seed_default_session_if_empty(
                trading_date=now_utc.date(),
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                atr_value=risk.atr_14,
            )

        scheduler_first = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
        )
        sent_first = await scheduler_first.run_morning_briefing_job(now_utc)
        assert sent_first is True
        assert len(notifier.messages) == 1

        # Simulate process restart on the same calendar date -> DB guard blocks duplicate send.
        scheduler_restarted = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
        )
        sent_second = await scheduler_restarted.run_morning_briefing_job(
            now_utc + timedelta(minutes=3)
        )
        assert sent_second is False
        assert len(notifier.messages) == 1

        async with factory() as verify_session:
            playbook = await WorkflowRepository(verify_session).get_latest_playbook("XAUUSD")
            assert playbook is not None
            assert playbook.briefing_sent_at is not None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_trigger_poll_cycle_deterministic_silent_and_alert() -> None:
    """24/7 poll stays silent mid-range, alerts on Scenario A breakout, and skips when REVIEWED."""
    factory, engine = await _make_isolated_db()
    try:
        settings = Settings(database_url="sqlite+aiosqlite:///:memory:", workflow_timezone="UTC")
        notifier = RecordingNotifier(succeed=True, mode="telegram")
        now_utc = datetime(2026, 12, 14, 14, 0, tzinfo=UTC)  # Monday market open

        async with factory() as session:
            repo = WorkflowRepository(session)
            risk = calculate_risk_calibration(
                RiskCalibrationInput(
                    account_balance=settings.default_account_balance,
                    risk_pct=settings.default_risk_pct,
                    planned_entry=Decimal("2742.8500"),
                    candidate_invalidation=Decimal("2718.5000"),
                    atr_14=Decimal("18.4500"),
                    atr_multiplier=settings.default_atr_multiplier,
                )
            )
            await repo.seed_default_session_if_empty(
                trading_date=now_utc.date(),
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                atr_value=risk.atr_14,
            )

        stub_feed = StubMarketFeedClient(spot_price=Decimal("2742.8500"))
        scheduler = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
            market_feed=stub_feed,
        )

        # Mid-range price -> silent, zero alerts, watcher active.
        res_silent = await scheduler.run_trigger_poll_cycle(now_utc)
        assert res_silent is not None
        assert res_silent.silent is True
        assert res_silent.triggered_count == 0
        assert len(notifier.messages) == 0
        assert scheduler.get_status(now_utc).watcher_active is True
        assert scheduler.get_status(now_utc).last_trigger_poll_at_utc == now_utc

        # Price crosses Scenario A breakout (>= 2748.0000) -> deterministic alert dispatched.
        stub_feed.spot_price = Decimal("2750.0000")
        res_breakout = await scheduler.run_trigger_poll_cycle(now_utc + timedelta(seconds=60))
        assert res_breakout is not None
        assert res_breakout.silent is False
        assert res_breakout.triggered_count == 1
        assert res_breakout.events[0].scenario_code == "A"
        assert len(notifier.messages) == 1

        # 20 minutes later (past 900s cooldown), same Scenario A stays suppressed for the day.
        stub_feed.spot_price = Decimal("2752.0000")
        res_repeat = await scheduler.run_trigger_poll_cycle(now_utc + timedelta(minutes=21))
        assert res_repeat is not None
        assert res_repeat.silent is True
        assert res_repeat.triggered_count == 0
        assert res_repeat.suppressed_codes == ["A"]
        assert len(notifier.messages) == 1

        # Transition to REVIEWED -> poll cycle skips cleanly and marks watcher inactive.
        async with factory() as session:
            repo = WorkflowRepository(session)
            playbook = await repo.get_latest_playbook("XAUUSD")
            assert playbook is not None
            await repo.update_playbook_status(playbook, PlaybookStatus.REVIEWED)

        res_reviewed = await scheduler.run_trigger_poll_cycle(now_utc + timedelta(seconds=120))
        assert res_reviewed is None
        assert scheduler.get_status(now_utc + timedelta(seconds=120)).watcher_active is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_trigger_poll_cycle_skips_during_weekend_closure() -> None:
    """Weekend market closure (Sat 05:00 MYT - Mon 06:00 MYT) skips polling and alerts."""
    factory, engine = await _make_isolated_db()
    try:
        settings = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            workflow_timezone="Asia/Kuala_Lumpur",
        )
        notifier = RecordingNotifier(succeed=True, mode="telegram")
        tz_myt = timezone(timedelta(hours=8))

        async with factory() as session:
            repo = WorkflowRepository(session)
            risk = calculate_risk_calibration(
                RiskCalibrationInput(
                    account_balance=settings.default_account_balance,
                    risk_pct=settings.default_risk_pct,
                    planned_entry=Decimal("2742.8500"),
                    candidate_invalidation=Decimal("2718.5000"),
                    atr_14=Decimal("18.4500"),
                    atr_multiplier=settings.default_atr_multiplier,
                )
            )
            await repo.seed_default_session_if_empty(
                trading_date=datetime(2026, 12, 13, tzinfo=tz_myt).date(),
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                atr_value=risk.atr_14,
            )

        stub_feed = StubMarketFeedClient(spot_price=Decimal("2760.0000"))
        scheduler = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
            market_feed=stub_feed,
        )

        closed_times = [
            datetime(2026, 12, 12, 5, 0, tzinfo=tz_myt).astimezone(UTC),  # Sat 05:00 MYT
            datetime(2026, 12, 13, 15, 0, tzinfo=tz_myt).astimezone(UTC),  # Sun 15:00 MYT
            datetime(2026, 12, 14, 5, 59, tzinfo=tz_myt).astimezone(UTC),  # Mon 05:59 MYT
        ]
        for ts in closed_times:
            res = await scheduler.run_trigger_poll_cycle(ts)
            assert res is None
            assert scheduler.get_status(ts).watcher_active is False

        assert stub_feed.fetch_calls == 0
        assert len(notifier.messages) == 0

        # Monday 06:00 MYT -> market opens, poll runs and dispatches Scenario A once.
        open_ts = datetime(2026, 12, 14, 6, 0, tzinfo=tz_myt).astimezone(UTC)
        res_open = await scheduler.run_trigger_poll_cycle(open_ts)
        assert res_open is not None
        assert res_open.silent is False
        assert res_open.triggered_count == 1
        assert stub_feed.fetch_calls == 1
        assert len(notifier.messages) == 1
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_tick_once_triggers_scheduled_windows_once_per_day() -> None:
    """tick_once must trigger 04:43 review, 05:00 premarket, and 08:00 briefing once per day."""
    factory, engine = await _make_isolated_db()
    try:
        settings = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            workflow_timezone="Asia/Kuala_Lumpur",
            gemini_api_key=None,
            llm_api_key=None,
        )
        notifier = RecordingNotifier(succeed=True, mode="telegram")
        stub_feed = StubMarketFeedClient(spot_price=Decimal("2742.8500"))
        scheduler = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
            market_feed=stub_feed,
        )

        tz_plus_8 = timezone(timedelta(hours=8))
        review_t1 = datetime(2026, 12, 13, 4, 43, tzinfo=tz_plus_8).astimezone(UTC)
        review_t2 = datetime(2026, 12, 13, 4, 44, tzinfo=tz_plus_8).astimezone(UTC)
        briefing_t1 = datetime(2026, 12, 13, 8, 0, tzinfo=tz_plus_8).astimezone(UTC)

        # Call review window twice 1 minute apart
        ran_r1 = await scheduler.tick_once(review_t1)
        ran_r2 = await scheduler.tick_once(review_t2)
        assert "review" in ran_r1
        assert "review" not in ran_r2

        # Call premarket job directly (avoid Yahoo network timeout in test) & verify duplicate guard
        scheduler._last_premarket_date = None
        called_premarket = 0

        async def _fake_premarket(now_utc: datetime | None = None) -> bool:
            nonlocal called_premarket
            called_premarket += 1
            scheduler._last_premarket_at_utc = now_utc or datetime.now(UTC)
            return True

        scheduler.run_premarket_job = _fake_premarket  # type: ignore[method-assign]
        premarket_t1 = datetime(2026, 12, 13, 5, 0, tzinfo=tz_plus_8).astimezone(UTC)
        ran_p1 = await scheduler.tick_once(premarket_t1)
        ran_p2 = await scheduler.tick_once(premarket_t1 + timedelta(minutes=1))
        assert "premarket" in ran_p1
        assert "premarket" not in ran_p2
        assert called_premarket == 1

        # Call briefing window twice
        ran_b1 = await scheduler.tick_once(briefing_t1)
        ran_b2 = await scheduler.tick_once(briefing_t1 + timedelta(minutes=2))
        assert "briefing" in ran_b1
        assert "briefing" not in ran_b2
        assert len(notifier.messages) == 1
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_lifespan_starts_and_stops_scheduler_without_task_leak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FastAPI lifespan starts scheduler when enabled and stops cleanly without leaked tasks."""
    # Default create_app() under pytest auto-disables the background scheduler.
    default_app = main_module.create_app()
    assert default_app.state.scheduler.enabled is False

    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    mem_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(main_module, "engine", test_engine)
    monkeypatch.setattr(main_module, "async_session_factory", mem_factory)

    app = main_module.create_app(enable_scheduler=True)
    app.state.scheduler._market_feed = StubMarketFeedClient(Decimal("2742.8500"))

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with mem_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _override_get_db

    try:
        async with app.router.lifespan_context(app):
            assert app.state.scheduler.running is True
            task_ref = app.state.scheduler._task
            assert task_ref is not None
            assert not task_ref.done()

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/scheduler/status")
                assert response.status_code == 200
                payload = response.json()
                assert payload["enabled"] is True
                assert payload["running"] is True
                assert payload["next_run_label"] in {
                    "04:43 Review",
                    "05:00 Premarket",
                    "08:00 Briefing",
                }

        assert app.state.scheduler.running is False
        assert app.state.scheduler._task is None
        assert task_ref.done()
    finally:
        await test_engine.dispose()
