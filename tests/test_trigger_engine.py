"""Deterministic Decimal unit tests for engine/trigger_engine.py."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ai_trading_manager.engine.trigger_engine import (
    evaluate_trigger_rules,
    is_spot_gold_weekend_closed,
)
from ai_trading_manager.schemas.trigger import TriggerEvaluationInput


def _base_input(**overrides: object) -> TriggerEvaluationInput:
    defaults: dict[str, object] = {
        "playbook_id": 1,
        "symbol": "XAUUSD",
        "playbook_status": "WATCHING",
        "current_price": Decimal("2740.0000"),
        "dxy_price": Decimal("104.5000"),
        "breakout_price": Decimal("2748.0000"),
        "pullback_low": Decimal("2728.4000"),
        "pullback_high": Decimal("2732.0000"),
        "invalidation_level": Decimal("2718.5000"),
        "max_position_size": Decimal("41.0677"),
        "dxy_hedge_threshold": Decimal("105.2000"),
        "last_triggered_at_by_code": {},
        "cooldown_seconds": 900,
        "evaluated_at": datetime(2026, 12, 14, 14, 0, tzinfo=UTC),  # Monday 22:00 MYT (market open)
    }
    defaults.update(overrides)
    return TriggerEvaluationInput.model_validate(defaults)


def test_silent_by_default_when_price_mid_range() -> None:
    """Mid-range ticks produce zero matches and silent=True (NFR-7)."""
    result = evaluate_trigger_rules(_base_input(current_price=Decimal("2740.0000")))
    assert result.silent is True
    assert result.matches == []
    assert result.suppressed_codes == []


def test_scenario_a_breakout_and_scenario_b_pullback() -> None:
    """Breakout >= breakout_price fires Scenario A; pullback zone fires Scenario B."""
    res_a = evaluate_trigger_rules(_base_input(current_price=Decimal("2748.0000")))
    assert res_a.silent is False
    assert len(res_a.matches) == 1
    assert res_a.matches[0].scenario_code == "A"
    assert res_a.matches[0].direction == "LONG"
    assert res_a.matches[0].max_position_size == Decimal("41.0677")

    res_b = evaluate_trigger_rules(_base_input(current_price=Decimal("2730.0000")))
    assert res_b.silent is False
    assert len(res_b.matches) == 1
    assert res_b.matches[0].scenario_code == "B"
    assert res_b.matches[0].direction == "LONG"


def test_scenario_c_hard_invalidation_overrides_hedge() -> None:
    """Price <= invalidation_level fires FLAT Scenario C and suppresses A/B/HEDGE."""
    res_c = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2718.5000"),
            dxy_price=Decimal("106.0000"),  # would otherwise fire HEDGE
        )
    )
    assert res_c.silent is False
    assert len(res_c.matches) == 1
    assert res_c.matches[0].scenario_code == "C"
    assert res_c.matches[0].direction == "FLAT"
    assert res_c.matches[0].max_position_size == Decimal("0.0000")


def test_dxy_hedge_patch_cuts_max_position_size_by_half_round_down() -> None:
    """DXY > threshold triggers HEDGE REDUCE with exact 50% size rounded DOWN."""
    res_hedge = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2749.0000"),
            dxy_price=Decimal("105.3500"),
            max_position_size=Decimal("41.0677"),
        )
    )
    assert res_hedge.silent is False
    codes = {m.scenario_code: m for m in res_hedge.matches}
    assert set(codes.keys()) == {"A", "HEDGE"}
    assert codes["HEDGE"].direction == "REDUCE"
    # 41.0677 * 0.50 = 20.53385 -> ROUND_DOWN to 20.5338
    assert codes["HEDGE"].max_position_size == Decimal("20.5338")


def test_per_playbook_single_fire_dedup_suppresses_after_cooldown_elapses() -> None:
    """Once a scenario is alerted for a playbook, it never re-fires even hours later."""
    now_utc = datetime(2026, 12, 14, 14, 0, tzinfo=UTC)
    two_hours_ago = now_utc - timedelta(hours=2)

    # Scenario A already alerted -> stays suppressed well past 900s cooldown; unalerted HEDGE fires.
    suppressed = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2752.0000"),
            dxy_price=Decimal("105.4000"),
            already_alerted_codes={"A"},
            evaluated_at=now_utc,
        )
    )
    assert suppressed.silent is False
    assert [m.scenario_code for m in suppressed.matches] == ["HEDGE"]
    assert suppressed.suppressed_codes == ["A"]

    # Default single_fire_per_playbook=True also suppresses via naive SQLite last_triggered_at.
    naive_two_hours_ago = two_hours_ago.replace(tzinfo=None)
    still_suppressed = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2752.0000"),
            dxy_price=Decimal("104.5000"),
            last_triggered_at_by_code={"A": naive_two_hours_ago},
            cooldown_seconds=900,
            evaluated_at=now_utc,
        )
    )
    assert still_suppressed.silent is True
    assert still_suppressed.matches == []
    assert still_suppressed.suppressed_codes == ["A"]


def test_unnotified_retry_respects_cooldown_when_single_fire_disabled() -> None:
    """Unsent failures may retry only after cooldown_seconds elapses."""
    now_utc = datetime(2026, 12, 14, 14, 0, tzinfo=UTC)
    naive_recent = datetime(2026, 12, 14, 13, 55, 0)

    in_cooldown = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2750.0000"),
            last_triggered_at_by_code={"A": naive_recent},
            single_fire_per_playbook=False,
            cooldown_seconds=900,
            evaluated_at=now_utc,
        )
    )
    assert in_cooldown.silent is True
    assert in_cooldown.suppressed_codes == ["A"]

    after_cooldown = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2750.0000"),
            last_triggered_at_by_code={"A": now_utc - timedelta(seconds=901)},
            single_fire_per_playbook=False,
            cooldown_seconds=900,
            evaluated_at=now_utc,
        )
    )
    assert after_cooldown.silent is False
    assert [m.scenario_code for m in after_cooldown.matches] == ["A"]


@pytest.mark.parametrize(
    ("myt_dt", "expected_closed"),
    [
        (datetime(2026, 12, 12, 4, 59, tzinfo=timezone(timedelta(hours=8))), False),  # Sat 04:59
        (datetime(2026, 12, 12, 5, 0, tzinfo=timezone(timedelta(hours=8))), True),  # Sat 05:00
        (datetime(2026, 12, 13, 15, 0, tzinfo=timezone(timedelta(hours=8))), True),  # Sun 15:00
        (datetime(2026, 12, 14, 5, 59, tzinfo=timezone(timedelta(hours=8))), True),  # Mon 05:59
        (datetime(2026, 12, 14, 6, 0, tzinfo=timezone(timedelta(hours=8))), False),  # Mon 06:00
    ],
)
def test_weekend_closure_silence_boundaries(myt_dt: datetime, expected_closed: bool) -> None:
    """Spot gold weekend closure (Sat 05:00 MYT - Mon 06:00 MYT) silences trigger alerts."""
    dt_utc = myt_dt.astimezone(UTC)
    assert is_spot_gold_weekend_closed(dt_utc) is expected_closed

    result = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2760.0000"),
            dxy_price=Decimal("106.0000"),
            respect_weekend_closure=True,
            evaluated_at=dt_utc,
        )
    )
    if expected_closed:
        assert result.silent is True
        assert result.matches == []
    else:
        assert result.silent is False
        assert {m.scenario_code for m in result.matches} == {"A", "HEDGE"}


@pytest.mark.parametrize("status", ["DRAFT", "RED_TEAM_REVIEW", "REJECTED", "REVIEWED", "FAILED"])
def test_non_watching_statuses_stay_silent(status: str) -> None:
    """Only WATCHING and TRIGGERED playbooks are actively evaluated."""
    res = evaluate_trigger_rules(
        _base_input(playbook_status=status, current_price=Decimal("2755.0000"))
    )
    assert res.silent is True
    assert res.matches == []
