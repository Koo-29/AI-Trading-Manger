"""Deterministic Decimal unit tests for engine/trigger_engine.py."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from ai_trading_manager.engine.trigger_engine import evaluate_trigger_rules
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
        "evaluated_at": datetime(2026, 12, 12, 14, 0, tzinfo=UTC),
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


def test_cooldown_deduplication_and_naive_datetime_normalization() -> None:
    """Duplicate ticks inside cooldown_seconds are suppressed; allowed after cooldown elapses."""
    now_utc = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)
    naive_recent = datetime(2026, 12, 12, 13, 55, 0)  # 5 minutes ago, naive UTC from SQLite

    suppressed = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2750.0000"),
            last_triggered_at_by_code={"A": naive_recent},
            cooldown_seconds=900,
            evaluated_at=now_utc,
        )
    )
    assert suppressed.silent is True
    assert suppressed.matches == []
    assert suppressed.suppressed_codes == ["A"]

    expired = evaluate_trigger_rules(
        _base_input(
            current_price=Decimal("2750.0000"),
            last_triggered_at_by_code={"A": now_utc - timedelta(seconds=901)},
            cooldown_seconds=900,
            evaluated_at=now_utc,
        )
    )
    assert expired.silent is False
    assert len(expired.matches) == 1
    assert expired.matches[0].scenario_code == "A"


@pytest.mark.parametrize("status", ["DRAFT", "RED_TEAM_REVIEW", "REJECTED", "REVIEWED", "FAILED"])
def test_non_watching_statuses_stay_silent(status: str) -> None:
    """Only WATCHING and TRIGGERED playbooks are actively evaluated."""
    res = evaluate_trigger_rules(
        _base_input(playbook_status=status, current_price=Decimal("2755.0000"))
    )
    assert res.silent is True
    assert res.matches == []
