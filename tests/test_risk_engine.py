"""Pure Decimal unit tests for deterministic engine/risk_engine.py."""

from decimal import Decimal

import pytest

from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    calculate_risk_calibration,
    format_currency_2,
    format_decimal_4,
    format_lots,
    format_oz_2,
    oz_to_lots,
)


def test_risk_calibration_exact_decimal_long_baseline() -> None:
    """Verify exact Decimal sizing for baseline XAU/USD setup ($100k, 1% risk)."""
    result = calculate_risk_calibration(
        RiskCalibrationInput(
            account_balance=Decimal("100000.00"),
            risk_pct=Decimal("0.01"),
            planned_entry=Decimal("2742.8500"),
            candidate_invalidation=Decimal("2718.5000"),
            atr_14=Decimal("18.4500"),
            atr_multiplier=Decimal("1.20"),
            correlation_haircut=Decimal("1.00"),
        )
    )

    assert result.risk_budget_pct == Decimal("1.00")
    assert result.risk_budget_usd == Decimal("1000.00")
    # Candidate distance = 24.3500 >= ATR floor (18.45 * 1.20 = 22.1400)
    assert result.stop_distance == Decimal("24.3500")
    assert result.invalidation_level == Decimal("2718.5000")
    # 1000 / 24.35 = 41.0677618... -> rounded DOWN to 41.0677 oz
    assert result.max_position_size == Decimal("41.0677")
    assert result.max_position_size_lots == Decimal("0.41")
    assert format_decimal_4(result.max_position_size) == "41.0677"
    assert format_lots(result.max_position_size) == "0.41"
    assert format_currency_2(result.risk_budget_usd) == "1,000.00"


def test_risk_calibration_enforces_atr_floor_when_stop_too_tight() -> None:
    """Deterministic ATR floor overrides overly tight LLM candidate invalidation."""
    result = calculate_risk_calibration(
        RiskCalibrationInput(
            account_balance=Decimal("100000.00"),
            risk_pct=Decimal("0.01"),
            planned_entry=Decimal("2742.8500"),
            candidate_invalidation=Decimal("2740.0000"),  # too tight (2.85 < 22.14)
            atr_14=Decimal("18.4500"),
            atr_multiplier=Decimal("1.20"),
        )
    )

    assert result.stop_distance == Decimal("22.1400")
    assert result.invalidation_level == Decimal("2720.7100")
    # 1000 / 22.14 = 45.167118... -> rounded DOWN to 45.1671 oz
    assert result.max_position_size == Decimal("45.1671")


def test_risk_calibration_applies_correlation_haircut() -> None:
    """Verify correlation anomaly haircut scales down max position size deterministically."""
    result = calculate_risk_calibration(
        RiskCalibrationInput(
            account_balance=Decimal("100000.00"),
            risk_pct=Decimal("0.01"),
            planned_entry=Decimal("2742.8500"),
            candidate_invalidation=Decimal("2718.5000"),
            atr_14=Decimal("18.4500"),
            correlation_haircut=Decimal("0.70"),
        )
    )

    # (1000 / 24.35) * 0.70 = 28.747433... -> rounded DOWN to 28.7474
    assert result.max_position_size == Decimal("28.7474")


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("account_balance", Decimal("0")),
        ("risk_pct", Decimal("0")),
        ("risk_pct", Decimal("1.5")),
        ("planned_entry", Decimal("-10")),
        ("atr_14", Decimal("0")),
        ("correlation_haircut", Decimal("0")),
    ],
)
def test_risk_calibration_rejects_invalid_inputs(field: str, bad_value: Decimal) -> None:
    """Invalid risk parameters raise ValueError instead of silently dividing by zero."""
    kwargs = {
        "account_balance": Decimal("100000"),
        "risk_pct": Decimal("0.01"),
        "planned_entry": Decimal("2742.85"),
        "candidate_invalidation": Decimal("2718.50"),
        "atr_14": Decimal("18.45"),
        "correlation_haircut": Decimal("1.00"),
    }
    kwargs[field] = bad_value
    with pytest.raises(ValueError):
        calculate_risk_calibration(RiskCalibrationInput(**kwargs))


@pytest.mark.parametrize(
    ("oz_val", "expected_lots", "expected_oz2"),
    [
        (Decimal("100.0000"), Decimal("1.00"), "100.00"),
        (Decimal("32.2355"), Decimal("0.32"), "32.24"),
        (Decimal("41.0677"), Decimal("0.41"), "41.07"),
        (Decimal("0.5000"), Decimal("0.01"), "0.50"),
        (Decimal("0.0000"), Decimal("0.00"), "0.00"),
    ],
)
def test_oz_to_lots_round_down_and_min_clamp(
    oz_val: Decimal,
    expected_lots: Decimal,
    expected_oz2: str,
) -> None:
    """1.00 Lot = 100 oz rounded DOWN with 0.01 min clamp for positive exposure."""
    assert oz_to_lots(oz_val) == expected_lots
    assert format_lots(oz_val) == f"{expected_lots:f}"
    assert format_oz_2(oz_val) == expected_oz2
