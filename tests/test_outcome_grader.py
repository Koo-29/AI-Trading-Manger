"""Unit & integration tests for deterministic outcome grading and performance analytics."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.db.models.enums import PlaybookOutcome, PlaybookStatus, RedTeamVerdict
from ai_trading_manager.db.models.workflow import DailyPlaybook, RedTeamReview, TriggerEvent
from ai_trading_manager.engine.outcome_grader import (
    OutcomeGradeInput,
    aggregate_performance_metrics,
    grade_playbook_outcome,
)
from ai_trading_manager.schemas.market import OHLCVBar


def _trigger(
    scenario_code: str,
    trigger_price: str,
    triggered_at: datetime,
    playbook_id: int = 1,
    direction: str = "LONG",
) -> TriggerEvent:
    return TriggerEvent(
        playbook_id=playbook_id,
        scenario_code=scenario_code,
        direction=direction,
        trigger_price=Decimal(trigger_price),
        invalidation_level=Decimal("2720.0000"),
        max_position_size=Decimal("40.0000"),
        rule_matched=f"Test {scenario_code}",
        triggered_at=triggered_at,
    )


def _bar(ts: datetime, high: str, low: str, close: str) -> OHLCVBar:
    return OHLCVBar(
        timestamp=ts,
        open=Decimal(close),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
    )


def test_grade_no_trade_when_untriggered() -> None:
    """Un-triggered playbooks grade NO_TRADE with realized_r=None."""
    res = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[],
        )
    )
    assert res.outcome == PlaybookOutcome.NO_TRADE
    assert res.realized_r is None


def test_grade_scenario_a_win_tp2_and_tp1_before_sl() -> None:
    """Scenario A reaches TP2 (2.00R) or TP1 (1.50R/midpoint 0.50R) before SL."""
    t0 = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    trig = _trigger("A", "2750.0000", t0)
    # Breakout=2750, TP2=2780, SL=2720 -> risk=30, TP1=2765 (0.50R), TP2=2780 (1.00R)
    win_tp2 = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[trig],
            intraday_bars=[
                _bar(t0 + timedelta(hours=1), "2766.0000", "2745.0000", "2764.0000"),
                _bar(t0 + timedelta(hours=2), "2781.0000", "2760.0000", "2779.0000"),
            ],
        )
    )
    assert win_tp2.outcome == PlaybookOutcome.WIN
    assert win_tp2.realized_r == Decimal("1.00")

    # Reached TP1 then dropped to SL later -> graded WIN at TP1 (0.50R)
    win_tp1 = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[trig],
            intraday_bars=[
                _bar(t0 + timedelta(hours=1), "2766.0000", "2745.0000", "2760.0000"),
                _bar(t0 + timedelta(hours=2), "2761.0000", "2719.0000", "2721.0000"),
            ],
        )
    )
    assert win_tp1.outcome == PlaybookOutcome.WIN
    assert win_tp1.realized_r == Decimal("0.50")


def test_grade_same_bar_sl_tie_break_is_conservative_loss() -> None:
    """If the same intraday bar breaches SL before TP1 is confirmed, grade LOSS (-1.00R)."""
    t0 = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    trig = _trigger("A", "2750.0000", t0)
    res = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[trig],
            intraday_bars=[
                _bar(t0 + timedelta(hours=1), "2782.0000", "2718.0000", "2725.0000"),
            ],
        )
    )
    assert res.outcome == PlaybookOutcome.LOSS
    assert res.realized_r == Decimal("-1.00")


def test_grade_scenario_b_win_and_expired_mtm() -> None:
    """Scenario B uses breakout as TP1; unhit trades record mark-to-market EXPIRED R."""
    t0 = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
    # Scenario B entry=2730, SL=2720 (risk=10), TP1=breakout=2750 (2.00R), TP2=2780 (5.00R)
    trig_b = _trigger("B", "2730.0000", t0)
    win_b = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[trig_b],
            intraday_bars=[
                _bar(t0 + timedelta(hours=1), "2752.0000", "2728.0000", "2749.0000"),
            ],
        )
    )
    assert win_b.outcome == PlaybookOutcome.WIN
    assert win_b.realized_r == Decimal("2.00")

    # Neither TP1 nor SL hit -> mark-to-market close 2736 -> +0.60R EXPIRED
    exp_b = grade_playbook_outcome(
        OutcomeGradeInput(
            breakout_price=Decimal("2750.0000"),
            target_price=Decimal("2780.0000"),
            invalidation_level=Decimal("2720.0000"),
            triggers=[trig_b],
            intraday_bars=[
                _bar(t0 + timedelta(hours=1), "2740.0000", "2725.0000", "2736.0000"),
            ],
        )
    )
    assert exp_b.outcome == PlaybookOutcome.EXPIRED
    assert exp_b.realized_r == Decimal("0.60")


def test_aggregate_excludes_no_trade_from_win_rate_denominator() -> None:
    """NO_TRADE rows do not dilute Signal Win Rate denominator."""
    pbs = [
        DailyPlaybook(
            id=1,
            trading_date=date(2026, 12, 9),
            symbol="XAUUSD",
            status=PlaybookStatus.REVIEWED,
            revision_round=2,
            thesis_summary="Win setup",
            scenarios_json=[],
            spot_price=Decimal("2740"),
            breakout_price=Decimal("2750"),
            target_price=Decimal("2780"),
            invalidation_level=Decimal("2720"),
            outcome=PlaybookOutcome.WIN.value,
            realized_r=Decimal("1.50000000"),
        ),
        DailyPlaybook(
            id=2,
            trading_date=date(2026, 12, 10),
            symbol="XAUUSD",
            status=PlaybookStatus.REVIEWED,
            revision_round=1,
            thesis_summary="No trade setup",
            scenarios_json=[],
            spot_price=Decimal("2740"),
            breakout_price=Decimal("2750"),
            target_price=Decimal("2780"),
            invalidation_level=Decimal("2720"),
            outcome=PlaybookOutcome.NO_TRADE.value,
            realized_r=None,
        ),
        DailyPlaybook(
            id=3,
            trading_date=date(2026, 12, 11),
            symbol="XAUUSD",
            status=PlaybookStatus.REVIEWED,
            revision_round=1,
            thesis_summary="Loss setup",
            scenarios_json=[],
            spot_price=Decimal("2740"),
            breakout_price=Decimal("2750"),
            target_price=Decimal("2780"),
            invalidation_level=Decimal("2720"),
            outcome=PlaybookOutcome.LOSS.value,
            realized_r=Decimal("-1.00000000"),
        ),
    ]
    agg = aggregate_performance_metrics(pbs, guardrail_saves=3)
    assert agg.total_triggered == 2
    assert agg.wins == 1
    assert agg.losses == 1
    assert agg.no_trade_count == 1
    assert agg.win_rate == "50.0"
    assert agg.net_r == "0.50"
    assert agg.avg_win_r == "1.50"
    assert agg.guardrail_saves == 3
    assert [pt.cumulative_r for pt in agg.equity_curve] == ["1.50", "0.50"]


@pytest.mark.asyncio
async def test_api_run_review_grades_and_analytics_performance_backfills(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    """POST /agents/run-review grades playbook & GET /analytics/performance backfills history."""
    past_pb = DailyPlaybook(
        trading_date=date(2026, 12, 10),
        symbol="XAUUSD",
        status=PlaybookStatus.REVIEWED,
        revision_round=2,
        thesis_summary="Past triggered win",
        scenarios_json=[],
        spot_price=Decimal("2740.0000"),
        breakout_price=Decimal("2750.0000"),
        target_price=Decimal("2780.0000"),
        invalidation_level=Decimal("2720.0000"),
    )
    today_pb = DailyPlaybook(
        trading_date=date(2026, 12, 11),
        symbol="XAUUSD",
        status=PlaybookStatus.WATCHING,
        revision_round=1,
        thesis_summary="Reviewed via endpoint",
        scenarios_json=[],
        spot_price=Decimal("2745.0000"),
        breakout_price=Decimal("2750.0000"),
        target_price=Decimal("2780.0000"),
        invalidation_level=Decimal("2720.0000"),
    )
    db_session.add_all([past_pb, today_pb])
    await db_session.flush()

    db_session.add_all(
        [
            TriggerEvent(
                playbook_id=past_pb.id,
                scenario_code="A",
                direction="LONG",
                trigger_price=Decimal("2750.0000"),
                invalidation_level=Decimal("2720.0000"),
                max_position_size=Decimal("40.0000"),
                rule_matched="Breakout A",
                triggered_at=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
            ),
            TriggerEvent(
                playbook_id=today_pb.id,
                scenario_code="A",
                direction="LONG",
                trigger_price=Decimal("2750.0000"),
                invalidation_level=Decimal("2720.0000"),
                max_position_size=Decimal("40.0000"),
                rule_matched="Breakout A",
                triggered_at=datetime(2026, 12, 11, 12, 0, tzinfo=UTC),
            ),
            RedTeamReview(
                playbook_id=past_pb.id,
                revision_round=1,
                verdict=RedTeamVerdict.REJECTED,
                bear_case_summary="Missing DXY hedge",
                flaws_found=["No hedge"],
                required_hedges=["Cut 50%"],
                referenced_lesson_ids=[],
            ),
            TriggerEvent(
                playbook_id=past_pb.id,
                scenario_code="HEDGE",
                direction="REDUCE",
                trigger_price=Decimal("2745.0000"),
                invalidation_level=Decimal("2720.0000"),
                max_position_size=Decimal("20.0000"),
                rule_matched="DXY > 105.2000",
                triggered_at=datetime(2026, 12, 10, 14, 0, tzinfo=UTC),
            ),
        ]
    )
    await db_session.commit()

    review_res = await client.post(
        "/api/v1/agents/run-review",
        json={
            "playbook_id": today_pb.id,
            "actual_open": "2745.0000",
            "actual_high": "2782.0000",
            "actual_low": "2735.0000",
            "actual_close": "2776.0000",
        },
    )
    assert review_res.status_code == 200
    review_json = review_res.json()
    assert review_json["outcome"] == "WIN"
    assert review_json["realized_r"] == "1.00"

    perf_res = await client.get("/api/v1/analytics/performance")
    assert perf_res.status_code == 200
    perf = perf_res.json()

    # past_pb has trigger A + no intraday/OHLC -> graded OPEN (0.00R); today_pb -> WIN (1.00R)
    assert perf["totalTriggered"] == 2
    assert perf["wins"] == 1
    assert perf["openOrExpired"] == 1
    assert perf["winRate"] == "50.0"
    assert perf["netR"] == "1.00"
    assert perf["avgWinR"] == "1.00"
    assert perf["guardrailSaves"] == 2
    assert len(perf["equityCurve"]) == 2
