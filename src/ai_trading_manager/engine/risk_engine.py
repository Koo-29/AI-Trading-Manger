"""Deterministic Risk Sizing & Hard Invalidation Engine (Zero LLM, Decimal-only).

This module has ZERO LLM calls and ZERO database/ORM imports.
All calculations strictly use `decimal.Decimal` and cannot be overridden by generative agents.
"""

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

PRICE_QUANT = Decimal("0.0001")
SIZE_QUANT = Decimal("0.0001")
LOT_QUANT = Decimal("0.01")
MIN_NONZERO_LOT = Decimal("0.01")
OZ_PER_LOT = Decimal("100")
PCT_QUANT = Decimal("0.01")
ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class RiskCalibrationInput:
    """Inputs for deterministic ATR + correlation-adjusted risk calibration."""

    account_balance: Decimal
    risk_pct: Decimal
    planned_entry: Decimal
    candidate_invalidation: Decimal
    atr_14: Decimal
    atr_multiplier: Decimal = Decimal("1.20")
    correlation_haircut: Decimal = Decimal("1.00")
    event_risk_haircut: Decimal = Decimal("1.00")


@dataclass(frozen=True, slots=True)
class RiskCalibrationResult:
    """Authoritative deterministic risk outputs locked by the Risk Engine."""

    risk_budget_pct: Decimal
    risk_budget_usd: Decimal
    stop_distance: Decimal
    invalidation_level: Decimal
    max_position_size: Decimal
    atr_14: Decimal
    correlation_haircut: Decimal
    event_risk_haircut: Decimal = Decimal("1.0000")

    @property
    def max_position_size_lots(self) -> Decimal:
        """Convert authoritative ounce size to standard MT4/MT5 lots (1 Lot = 100 oz)."""
        return oz_to_lots(self.max_position_size)


def calculate_risk_calibration(params: RiskCalibrationInput) -> RiskCalibrationResult:
    """Compute hard invalidation level and max recommended position size using Decimal math.

    Rules:
    - `risk_budget_usd = account_balance * risk_pct`
    - `candidate_distance = abs(planned_entry - candidate_invalidation)`
    - `atr_floor_distance = atr_14 * atr_multiplier`
    - `stop_distance = max(candidate_distance, atr_floor_distance)` (guards tight/zero stops)
    - `invalidation_level`: preserves candidate if distance >= ATR floor, else widens to ATR floor
      below `planned_entry` (long bias default) or above `planned_entry` (short bias).
    - `max_position_size = (risk_budget_usd / stop_distance) * correlation_haircut`, rounded DOWN
      so exposure never exceeds the hard risk budget.
    """
    if params.account_balance <= ZERO:
        raise ValueError("account_balance must be strictly positive")
    if params.risk_pct <= ZERO or params.risk_pct > ONE:
        raise ValueError("risk_pct must be within (0, 1]")
    if params.planned_entry <= ZERO:
        raise ValueError("planned_entry must be strictly positive")
    if params.candidate_invalidation <= ZERO:
        raise ValueError("candidate_invalidation must be strictly positive")
    if params.atr_14 <= ZERO:
        raise ValueError("atr_14 must be strictly positive")
    if params.atr_multiplier <= ZERO:
        raise ValueError("atr_multiplier must be strictly positive")
    if params.correlation_haircut <= ZERO or params.correlation_haircut > ONE:
        raise ValueError("correlation_haircut must be within (0, 1]")
    if params.event_risk_haircut <= ZERO or params.event_risk_haircut > ONE:
        raise ValueError("event_risk_haircut must be within (0, 1]")

    risk_budget_usd = (params.account_balance * params.risk_pct).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    risk_budget_pct = (params.risk_pct * HUNDRED).quantize(PCT_QUANT, rounding=ROUND_HALF_UP)

    candidate_distance = abs(params.planned_entry - params.candidate_invalidation)
    atr_floor_distance = params.atr_14 * params.atr_multiplier

    is_short = params.candidate_invalidation > params.planned_entry
    if candidate_distance >= atr_floor_distance and candidate_distance > ZERO:
        stop_distance = candidate_distance
        locked_invalidation = params.candidate_invalidation
    else:
        stop_distance = atr_floor_distance
        locked_invalidation = (
            params.planned_entry + stop_distance
            if is_short
            else params.planned_entry - stop_distance
        )

    if stop_distance <= ZERO:
        raise ValueError("Computed stop_distance must be strictly positive")

    raw_size = risk_budget_usd / stop_distance
    adjusted_size = (raw_size * params.correlation_haircut * params.event_risk_haircut).quantize(
        SIZE_QUANT, rounding=ROUND_DOWN
    )

    return RiskCalibrationResult(
        risk_budget_pct=risk_budget_pct,
        risk_budget_usd=risk_budget_usd,
        stop_distance=stop_distance.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        invalidation_level=locked_invalidation.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        max_position_size=adjusted_size,
        atr_14=params.atr_14.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        correlation_haircut=params.correlation_haircut.quantize(
            PRICE_QUANT, rounding=ROUND_HALF_UP
        ),
        event_risk_haircut=params.event_risk_haircut.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
    )


def oz_to_lots(oz: Decimal) -> Decimal:
    """Convert troy ounces to standard MT4/MT5 lots (1.00 Lot = 100 oz), rounded DOWN."""
    if oz <= ZERO:
        return Decimal("0.00")
    lots = (oz / OZ_PER_LOT).quantize(LOT_QUANT, rounding=ROUND_DOWN)
    return max(lots, MIN_NONZERO_LOT)


def format_lots(oz: Decimal) -> str:
    """Format troy ounces as exact MT4/MT5 2-decimal lot string (e.g. '0.32')."""
    return f"{oz_to_lots(oz):f}"


def format_oz_2(oz: Decimal) -> str:
    """Format troy ounces to 2 decimal places for compact display (e.g. '32.24')."""
    return f"{oz.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):f}"


def format_decimal_4(value: Decimal) -> str:
    """Format a Decimal price/level/size verbatim to 4 decimal places without float conversion."""
    return f"{value.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP):f}"


def format_currency_2(value: Decimal) -> str:
    """Format a Decimal currency amount with comma separators and 2 decimal places."""
    return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"
