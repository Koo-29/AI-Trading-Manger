"""Offline tests for Forex Factory USD guardrails & two-step Gemini news grounding."""

import json
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.agents.orchestrator import AgentOrchestrator
from ai_trading_manager.agents.scheduler import WorkflowScheduler
from ai_trading_manager.bot.notifier import (
    TelegramDispatchResult,
    TelegramNotifier,
    format_playbook_briefing_message,
)
from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.base import Base
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    calculate_risk_calibration,
    oz_to_lots,
)
from ai_trading_manager.engine.trigger_engine import evaluate_trigger_rules
from ai_trading_manager.schemas.agents import PremarketRunRequest
from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.market import MarketFeedBundle
from ai_trading_manager.schemas.trigger import TriggerEvaluationInput
from ai_trading_manager.services.dashboard_service import DashboardService
from ai_trading_manager.services.economic_calendar import (
    EconomicCalendarClient,
    parse_forex_factory_xml,
)
from ai_trading_manager.services.market_feed import MarketFeedClient, build_fallback_bundle

SAMPLE_FF_XML = """<?xml version="1.0" encoding="UTF-8"?>
<weeklyevents>
  <event>
    <title>CPI m/m</title>
    <country>USD</country>
    <date>12-14-2026</date>
    <time>1:30pm</time>
    <impact>High</impact>
    <forecast>0.3%</forecast>
    <previous>0.2%</previous>
  </event>
  <event>
    <title>Retail Sales m/m</title>
    <country>USD</country>
    <date>12-14-2026</date>
    <time>15:00</time>
    <impact>Medium</impact>
    <forecast>0.5%</forecast>
    <previous>0.4%</previous>
  </event>
  <event>
    <title>German ZEW Economic Sentiment</title>
    <country>EUR</country>
    <date>12-14-2026</date>
    <time>10:00am</time>
    <impact>High</impact>
    <forecast>10.5</forecast>
    <previous>7.4</previous>
  </event>
  <event>
    <title>Crude Oil Inventories</title>
    <country>USD</country>
    <date>12-14-2026</date>
    <time>3:30pm</time>
    <impact>Low</impact>
    <forecast>-1.2M</forecast>
    <previous>0.5M</previous>
  </event>
  <event>
    <title>OPEC-JMMC Meetings</title>
    <country>ALL</country>
    <date>12-14-2026</date>
    <time>All Day</time>
    <impact>High</impact>
  </event>
</weeklyevents>
"""


class RecordingNotifier(TelegramNotifier):
    """Offline TelegramNotifier capturing outbound messages."""

    def __init__(self) -> None:
        super().__init__(bot_token="fake-token", chat_id="12345")
        self.messages: list[str] = []

    async def send_message(self, text: str) -> TelegramDispatchResult:
        self.messages.append(text)
        return TelegramDispatchResult(
            dispatched=True,
            mode="telegram",
            detail="OK",
            sent_at_utc=datetime.now(UTC),
        )


class StubMarketFeedClient(MarketFeedClient):
    """Fixed offline MarketFeedClient for scheduler trigger tests."""

    def __init__(self, spot_price: Decimal, dxy_price: Decimal = Decimal("104.5000")) -> None:
        super().__init__()
        self.spot_price = spot_price
        self.dxy_price = dxy_price

    async def fetch_market_bundle(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> MarketFeedBundle:
        return build_fallback_bundle("Stub bundle", anchor_gold_price=self.spot_price)

    async def fetch_spot_and_dxy(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> tuple[Decimal, Decimal | None]:
        return self.spot_price, self.dxy_price


def test_parse_forex_factory_xml_filters_usd_and_converts_myt() -> None:
    """Only USD High/Medium timed events are returned with accurate UTC->MYT (UTC+8)."""
    events = parse_forex_factory_xml(SAMPLE_FF_XML)
    assert len(events) == 2

    cpi = events[0]
    assert cpi.title == "CPI m/m"
    assert cpi.country == "USD"
    assert cpi.impact == "High"
    assert cpi.forecast == "0.3%"
    assert cpi.previous == "0.2%"
    # 12-14-2026 13:30 UTC == 12-14-2026 21:30 MYT (UTC+8)
    assert cpi.scheduled_at_utc == datetime(2026, 12, 14, 13, 30, tzinfo=UTC)
    assert cpi.scheduled_at_myt.hour == 21
    assert cpi.scheduled_at_myt.minute == 30

    retail = events[1]
    assert retail.title == "Retail Sales m/m"
    assert retail.impact == "Medium"
    assert retail.scheduled_at_utc == datetime(2026, 12, 14, 15, 0, tzinfo=UTC)
    assert retail.scheduled_at_myt.hour == 23


@pytest.mark.asyncio
async def test_economic_calendar_client_6h_ttl_cache_and_graceful_fallback() -> None:
    """Client caches XML for 6 hours, refreshes after TTL, and returns [] on HTTP failure."""
    fetch_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal fetch_count
        fetch_count += 1
        return httpx.Response(200, text=SAMPLE_FF_XML)

    settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        economic_calendar_enabled=True,
        economic_calendar_ttl_seconds=21600,
    )
    client = EconomicCalendarClient(
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    t0 = datetime(2026, 12, 14, 1, 0, tzinfo=UTC)
    first = await client.fetch_weekly_usd_events(now_utc=t0)
    second = await client.fetch_weekly_usd_events(now_utc=t0 + timedelta(hours=5, minutes=59))
    assert len(first) == 2
    assert len(second) == 2
    assert fetch_count == 1

    # After 6 hours TTL expires -> re-fetches once.
    third = await client.fetch_weekly_usd_events(now_utc=t0 + timedelta(hours=6, seconds=1))
    assert len(third) == 2
    assert fetch_count == 2

    # Failing upstream returns [] cleanly without raising.
    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    failing_client = EconomicCalendarClient(
        settings=settings,
        transport=httpx.MockTransport(fail_handler),
    )
    assert await failing_client.fetch_today_usd_events(now_utc=t0) == []


def test_event_risk_haircut_and_telegram_warning_banner() -> None:
    """High-impact USD release halves size cap and renders top Telegram warning banner."""
    base_risk = calculate_risk_calibration(
        RiskCalibrationInput(
            account_balance=Decimal("100000.00"),
            risk_pct=Decimal("0.01"),
            planned_entry=Decimal("2742.8500"),
            candidate_invalidation=Decimal("2718.5000"),
            atr_14=Decimal("18.4500"),
            event_risk_haircut=Decimal("1.00"),
        )
    )
    event_risk = calculate_risk_calibration(
        RiskCalibrationInput(
            account_balance=Decimal("100000.00"),
            risk_pct=Decimal("0.01"),
            planned_entry=Decimal("2742.8500"),
            candidate_invalidation=Decimal("2718.5000"),
            atr_14=Decimal("18.4500"),
            event_risk_haircut=Decimal("0.50"),
        )
    )
    assert event_risk.max_position_size == Decimal("20.5338")
    assert oz_to_lots(base_risk.max_position_size) == Decimal("0.41")
    assert oz_to_lots(event_risk.max_position_size) == Decimal("0.20")

    cpi_event = parse_forex_factory_xml(SAMPLE_FF_XML)[0]
    briefing = format_playbook_briefing_message(
        playbook_id=7,
        symbol="XAU/USD",
        status="WATCHING",
        invalidation_level="2718.5000",
        max_position_size="20.5338",
        spot_price="2742.8500",
        high_impact_events=[cpi_event],
    )
    assert briefing.startswith("⚠️ <b>USD HIGH-IMPACT EVENT TODAY — 50% SIZE CAP ACTIVE</b>")
    assert (
        "<code>21:30 MYT</code> · CPI m/m (Forecast: <code>0.3%</code>, Prev: <code>0.2%</code>)"
    ) in briefing
    assert "Volume (Max): <code>0.20</code> Lots (20.53 oz)" in briefing


@pytest.mark.asyncio
async def test_api_playbook_applies_50pct_event_haircut_when_high_impact_today(
    db_session: AsyncSession,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/api/v1/playbooks/today halves maxPositionSizeLots & exposes highImpactEvents."""
    tz_myt = timezone(timedelta(hours=8))
    today_myt = datetime.now(UTC).astimezone(tz_myt).date()
    today_event_utc = datetime(
        today_myt.year,
        today_myt.month,
        today_myt.day,
        13,
        30,
        tzinfo=UTC,
    )
    xml_today = f"""<weeklyevents>
      <event>
        <title>FOMC Statement</title>
        <country>USD</country>
        <date>{today_event_utc.strftime("%m-%d-%Y")}</date>
        <time>1:30pm</time>
        <impact>High</impact>
        <forecast>4.50%</forecast>
        <previous>4.75%</previous>
      </event>
    </weeklyevents>"""

    monkeypatch.setenv("ECONOMIC_CALENDAR_ENABLED", "true")
    get_settings.cache_clear()

    def cal_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=xml_today)

    cal_client = EconomicCalendarClient(
        settings=get_settings(),
        transport=httpx.MockTransport(cal_handler),
    )
    service = DashboardService(
        session=db_session,
        settings=get_settings(),
        calendar_client=cal_client,
    )
    playbook_dto = await service.get_playbook_today()
    assert playbook_dto.max_position_size_oz == "20.5338"
    assert playbook_dto.max_position_size_lots == "0.20"
    assert len(playbook_dto.high_impact_events) == 1
    assert playbook_dto.high_impact_events[0].title == "FOMC Statement"
    assert playbook_dto.node_payloads["engine/risk"]["event_risk_haircut"] == "0.5000"


def test_whipsaw_entry_lockout_preserves_hard_stop_loss() -> None:
    """[T-15m, T+15m] suppresses Scenario A/B entries while Scenario C SL stays active."""
    event_utc = datetime(2026, 12, 14, 13, 30, tzinfo=UTC)
    cpi_event = EconomicEvent(
        event_id="cpi-dec14",
        title="CPI m/m",
        country="USD",
        impact="High",
        scheduled_at_utc=event_utc,
        scheduled_at_myt=event_utc.astimezone(timezone(timedelta(hours=8))),
        forecast="0.3%",
        previous="0.2%",
    )

    def _input_at(
        eval_utc: datetime, current_price: Decimal, dxy: Decimal
    ) -> TriggerEvaluationInput:
        return TriggerEvaluationInput(
            playbook_id=1,
            symbol="XAUUSD",
            playbook_status="WATCHING",
            current_price=current_price,
            dxy_price=dxy,
            breakout_price=Decimal("2748.0000"),
            pullback_low=Decimal("2728.4000"),
            pullback_high=Decimal("2732.0000"),
            invalidation_level=Decimal("2718.5000"),
            max_position_size=Decimal("20.5338"),
            upcoming_high_impact_events=[cpi_event],
            evaluated_at=eval_utc,
        )

    # T - 10m inside lockout: breakout A suppressed, HEDGE and PRE_EVENT_HEDGE stay active.
    res_lockout = evaluate_trigger_rules(
        _input_at(event_utc - timedelta(minutes=10), Decimal("2755.0000"), Decimal("105.4000"))
    )
    assert "A" in res_lockout.suppressed_codes
    match_codes = {m.scenario_code for m in res_lockout.matches}
    assert "A" not in match_codes
    assert {"HEDGE", "PRE_EVENT_HEDGE"}.issubset(match_codes)

    # T - 5m inside lockout: Hard Stop Loss (Scenario C) ALWAYS fires!
    res_sl = evaluate_trigger_rules(
        _input_at(event_utc - timedelta(minutes=5), Decimal("2718.0000"), Decimal("104.5000"))
    )
    assert res_sl.silent is False
    assert [m.scenario_code for m in res_sl.matches] == ["C"]

    # T + 16m after lockout clears: Scenario A entry trigger resumes normally.
    res_after = evaluate_trigger_rules(
        _input_at(event_utc + timedelta(minutes=16), Decimal("2755.0000"), Decimal("104.5000"))
    )
    assert res_after.silent is False
    assert [m.scenario_code for m in res_after.matches] == ["A"]


@pytest.mark.asyncio
async def test_scheduler_fires_single_deduplicated_pre_event_hedge_at_t_minus_30m() -> None:
    """Scheduler emits one PRE_EVENT_HEDGE alert within T-30m and suppresses repeats."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    try:
        # Monday 2026-12-14 13:30 UTC (21:30 MYT) -> market open
        event_utc = datetime(2026, 12, 14, 13, 30, tzinfo=UTC)
        settings = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            workflow_timezone="Asia/Kuala_Lumpur",
            economic_calendar_enabled=True,
            pre_event_alert_minutes=30,
        )
        notifier = RecordingNotifier()
        cal_client = EconomicCalendarClient(
            settings=settings,
            transport=httpx.MockTransport(lambda _req: httpx.Response(200, text=SAMPLE_FF_XML)),
        )

        async with factory() as session:
            repo = WorkflowRepository(session)
            risk = calculate_risk_calibration(
                RiskCalibrationInput(
                    account_balance=settings.default_account_balance,
                    risk_pct=settings.default_risk_pct,
                    planned_entry=Decimal("2742.8500"),
                    candidate_invalidation=Decimal("2718.5000"),
                    atr_14=Decimal("18.4500"),
                    event_risk_haircut=Decimal("0.50"),
                )
            )
            await repo.seed_default_session_if_empty(
                trading_date=event_utc.date(),
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                atr_value=risk.atr_14,
            )

        scheduler = WorkflowScheduler(
            session_factory=factory,
            settings=settings,
            notifier=notifier,
            market_feed=StubMarketFeedClient(spot_price=Decimal("2742.0000")),
            calendar_client=cal_client,
        )

        # T - 25m -> single PRE_EVENT_HEDGE alert dispatched.
        res1 = await scheduler.run_trigger_poll_cycle(event_utc - timedelta(minutes=25))
        assert res1 is not None
        assert res1.silent is False
        assert [ev.scenario_code for ev in res1.events] == ["PRE_EVENT_HEDGE"]
        assert len(notifier.messages) == 1
        assert "Pre-Event Risk Alert" in notifier.messages[0]
        assert "CPI m/m" in notifier.messages[0]

        # T - 20m -> deduplicated and silent.
        res2 = await scheduler.run_trigger_poll_cycle(event_utc - timedelta(minutes=20))
        assert res2 is not None
        assert res2.silent is True
        assert "PRE_EVENT_HEDGE" in res2.suppressed_codes
        assert len(notifier.messages) == 1
    finally:
        await engine.dispose()


def _gemini_json_response(payload_dict: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload_dict)}]}}]},
    )


@pytest.mark.asyncio
async def test_two_step_gemini_news_grounding_and_prompt_injection(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Step 1 calls google_search without responseSchema; Step 2 injects digest + calendar."""
    monkeypatch.setenv("ECONOMIC_CALENDAR_ENABLED", "true")
    monkeypatch.setenv("ENABLE_NEWS_GROUNDING", "true")
    get_settings.cache_clear()

    grounding_payloads: list[dict[str, Any]] = []

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        # Step 1 Search Grounding call has tools=[{"google_search": {}}] and NO responseSchema
        if "tools" in body:
            grounding_payloads.append(body)
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": (
                                            "- Live Grounded Bullet: Spot gold steady ahead of "
                                            "US CPI release.\n"
                                            "- Fed speakers signal patience on rate trajectory."
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

        system_text = str(body["systemInstruction"]["parts"][0]["text"])
        if "News Analyst" in system_text:
            return _gemini_json_response(
                {
                    "summary": "Grounded CPI catalyst digest processed.",
                    "bias": "BULLISH",
                    "catalysts": ["US CPI m/m (21:30 MYT)", "Fed Policy Patience"],
                }
            )
        if "Macro Strategist" in system_text:
            return _gemini_json_response(
                {
                    "summary": "Macro yields cautious ahead of CPI.",
                    "bias": "NEUTRAL",
                    "ust_30y_yield_pct": "4.4820%",
                    "rate_cut_prob_pct": "66.00%",
                    "regime_tag": "Pre-CPI Event Compression",
                }
            )
        if "Market Sentiment" in system_text:
            return _gemini_json_response(
                {
                    "summary": "Balanced positioning pre-CPI.",
                    "bias": "NEUTRAL",
                    "cot_net_long": "245,000 Contracts",
                    "etf_flows_usd": "+$210.00M",
                    "price_in_score": 55,
                    "price_in_label": "55 / 100 · Moderate",
                    "candle_sentiment": "Pre-Event Consolidation",
                }
            )
        if "Lead XAU/USD Strategist" in system_text:
            return _gemini_json_response(
                {
                    "thesis_summary": "50% event-risk size cap active ahead of US CPI.",
                    "scenarios": [
                        {
                            "code": "A",
                            "title": "[A] Post-CPI Breakout -> Trend Long",
                            "condition": "XAU/USD >= 2748.0000 after lockout",
                            "action": "LONG",
                            "trigger_price": "2748.0000",
                            "target_price": "2775.0000",
                        },
                        {
                            "code": "B",
                            "title": "[B] Pullback -> Wait",
                            "condition": "EMA 52 zone",
                            "action": "WAIT_CONFIRM",
                            "trigger_price": "2730.0000",
                        },
                        {
                            "code": "C",
                            "title": "[C] Stop Loss",
                            "condition": "Below SL",
                            "action": "FLAT",
                            "trigger_price": "2718.5000",
                        },
                        {
                            "code": "HEDGE",
                            "title": "[+] DXY Hedge",
                            "condition": "If DXY > 105.2000 -> Cut exposure 50%",
                            "action": "REDUCE",
                            "trigger_price": "105.2000",
                        },
                    ],
                    "proposed_invalidation_level": "2718.5000",
                    "proposed_max_position_size": "20.0000",
                    "hedge_rules": ["If DXY > 105.2000 -> Cut exposure 50%"],
                    "applied_lesson_ids": [],
                }
            )
        if "Adversarial Red Team" in system_text:
            return _gemini_json_response(
                {
                    "verdict": "APPROVED",
                    "bear_case_summary": (
                        "50% CPI size cap + DXY hedge sufficiently bound tail risk."
                    ),
                    "flaws": [],
                    "required_hedges": ["If DXY > 105.2000 -> Cut exposure 50%"],
                    "referenced_lesson_ids": [],
                }
            )
        return httpx.Response(400)

    # Mock calendar returning today's CPI release so both grounding & 50% haircut activate.
    today_myt = datetime.now(UTC).astimezone(timezone(timedelta(hours=8))).date()
    today_xml = f"""<weeklyevents>
      <event>
        <title>CPI m/m</title>
        <country>USD</country>
        <date>{today_myt.strftime("%m-%d-%Y")}</date>
        <time>1:30pm</time>
        <impact>High</impact>
        <forecast>0.3%</forecast>
        <previous>0.2%</previous>
      </event>
    </weeklyevents>"""

    llm = GeminiStructuredClient(
        api_key="test-gemini-key",
        model="gemini-2.5-flash",
        transport=httpx.MockTransport(gemini_handler),
    )
    cal_client = EconomicCalendarClient(
        settings=get_settings(),
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, text=today_xml)),
    )
    feed = StubMarketFeedClient(spot_price=Decimal("2742.8500"))
    orchestrator = AgentOrchestrator(
        session=db_session,
        settings=get_settings(),
        llm_client=llm,
        feed_client=feed,
        calendar_client=cal_client,
    )

    res = await orchestrator.run_premarket_pipeline(
        PremarketRunRequest(max_red_team_rounds=1, dispatch_telegram=False, use_live_feed=True)
    )
    assert res.llm_mode == "gemini"
    assert len(grounding_payloads) == 1
    assert grounding_payloads[0]["tools"] == [{"google_search": {}}]
    assert "responseSchema" not in grounding_payloads[0]["generationConfig"]
    assert "responseMimeType" not in grounding_payloads[0]["generationConfig"]

    prompts_by_agent = dict(llm.recorded_prompts)
    for agent_key in ("agents/news", "agents/macro", "agents/strategist"):
        assert "CPI m/m" in prompts_by_agent[agent_key]
        assert (
            "Live Grounded Bullet: Spot gold steady ahead of US CPI release."
            in (prompts_by_agent[agent_key])
        )
