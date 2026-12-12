"""Deterministic Decimal unit tests for engine/indicators.py."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from ai_trading_manager.engine.indicators import (
    analyze_multi_timeframe_chart,
    calculate_atr_14,
    calculate_ema_52,
    calculate_ema_series,
    calculate_macd,
    compute_timeframe_indicators,
    resample_1h_to_4h,
)
from ai_trading_manager.schemas.market import OHLCVBar


def _bars_from_closes(
    closes: list[Decimal],
    spread: Decimal = Decimal("5.0000"),
    step: timedelta = timedelta(hours=1),
) -> list[OHLCVBar]:
    start = datetime(2026, 11, 1, tzinfo=UTC)
    bars: list[OHLCVBar] = []
    for idx, close_px in enumerate(closes):
        prev_close = closes[idx - 1] if idx > 0 else close_px
        high_px = max(close_px, prev_close) + spread
        low_px = min(close_px, prev_close) - spread
        bars.append(
            OHLCVBar(
                timestamp=start + (step * idx),
                open=prev_close,
                high=high_px,
                low=low_px,
                close=close_px,
                volume=Decimal("1000"),
            )
        )
    return bars


def test_atr_14_exact_wilder_decimal_on_constant_range() -> None:
    """Bars with constant high-low range and flat closes yield exact ATR(14)."""
    start = datetime(2026, 12, 1, tzinfo=UTC)
    bars = [
        OHLCVBar(
            timestamp=start + timedelta(hours=idx),
            open=Decimal("2700.0000"),
            high=Decimal("2705.0000"),
            low=Decimal("2695.0000"),
            close=Decimal("2700.0000"),
            volume=Decimal("500"),
        )
        for idx in range(20)
    ]
    atr = calculate_atr_14(bars)
    assert isinstance(atr, Decimal)
    assert atr == Decimal("10.0000")


def test_ema_52_and_support_resistance_classification() -> None:
    """Verify EMA 52 Decimal math and SUPPORT vs RESISTANCE classification."""
    rising_closes = [Decimal("2650") + (Decimal(i) * Decimal("2")) for i in range(65)]
    ema52 = calculate_ema_52(rising_closes)
    assert isinstance(ema52, Decimal)
    assert ema52 < rising_closes[-1]

    tf_out = compute_timeframe_indicators("4H", _bars_from_closes(rising_closes))
    assert tf_out.ema_52 == ema52
    assert tf_out.ema_52_bias == "SUPPORT"
    assert tf_out.bullish is True

    falling_closes = [Decimal("2850") - (Decimal(i) * Decimal("2")) for i in range(65)]
    tf_down = compute_timeframe_indicators("1H", _bars_from_closes(falling_closes))
    assert tf_down.ema_52_bias == "RESISTANCE"
    assert tf_down.latest_close < tf_down.ema_52


def test_macd_golden_cross_above_zero_and_death_cross_below_zero() -> None:
    """Verify MACD(12, 26, 9) detects golden cross above zero and death cross below zero."""
    # Strong uptrend -> 6-bar pullback -> 6-bar rally triggers golden cross above zero
    up_part = [Decimal("2600") + Decimal(i) * Decimal("3") for i in range(45)]
    dip_part = [up_part[-1] - Decimal(i) * Decimal("2") for i in range(1, 7)]
    surge_part = [dip_part[-1] + Decimal(j) * Decimal("7") for j in range(1, 7)]
    golden_closes = up_part + dip_part + surge_part

    golden_macd = calculate_macd(golden_closes, timeframe_label="4H")
    assert isinstance(golden_macd.macd_line, Decimal)
    assert golden_macd.macd_line > Decimal("0")
    assert golden_macd.cross_state == "GOLDEN_CROSS_ABOVE_ZERO"
    assert "Golden Cross Above Zero" in golden_macd.summary_label

    # Symmetric downtrend -> 6-bar bounce -> 6-bar drop triggers death cross below zero
    down_part = [Decimal("2900") - Decimal(i) * Decimal("3") for i in range(45)]
    bounce_part = [down_part[-1] + Decimal(i) * Decimal("2") for i in range(1, 7)]
    drop_part = [bounce_part[-1] - Decimal(j) * Decimal("7") for j in range(1, 7)]
    death_closes = down_part + bounce_part + drop_part

    death_macd = calculate_macd(death_closes, timeframe_label="1H")
    assert death_macd.macd_line < Decimal("0")
    assert death_macd.cross_state == "DEATH_CROSS_BELOW_ZERO"


def test_macd_detects_bullish_and_bearish_divergence() -> None:
    """Verify regular bullish and bearish price/MACD divergence detection."""
    # Bearish divergence: earlier peak in first half of 20-bar window, higher price / lower MACD
    up_part = [Decimal("2600") + Decimal(i) * Decimal("3") for i in range(45)]
    dip_part = [up_part[-1] - Decimal(i) * Decimal("2") for i in range(1, 7)]
    rally_part = [dip_part[-1] + Decimal(j) * Decimal("7") for j in range(1, 7)]
    bear_div = calculate_macd(up_part + dip_part + rally_part, timeframe_label="4H")
    assert bear_div.divergence == "BEARISH_DIVERGENCE"

    # Bullish divergence: earlier trough in first half of 20-bar window, lower price / higher MACD
    down_part = [Decimal("2900") - Decimal(i) * Decimal("3") for i in range(45)]
    bounce_part = [down_part[-1] + Decimal(i) * Decimal("2") for i in range(1, 7)]
    drop_part = [bounce_part[-1] - Decimal(j) * Decimal("7") for j in range(1, 7)]
    bull_div = calculate_macd(down_part + bounce_part + drop_part, timeframe_label="4H")
    assert bull_div.divergence == "BULLISH_DIVERGENCE"


def test_resample_1h_to_4h_and_multi_timeframe_chart() -> None:
    """Verify 1H->4H aggregation accuracy and full MultiTimeframeChartOutput construction."""
    start = datetime(2026, 12, 1, tzinfo=UTC)
    four_1h = [
        OHLCVBar(
            timestamp=start + timedelta(hours=0),
            open=Decimal("2700"),
            high=Decimal("2708"),
            low=Decimal("2698"),
            close=Decimal("2705"),
            volume=Decimal("100"),
        ),
        OHLCVBar(
            timestamp=start + timedelta(hours=1),
            open=Decimal("2705"),
            high=Decimal("2715"),
            low=Decimal("2702"),
            close=Decimal("2710"),
            volume=Decimal("200"),
        ),
        OHLCVBar(
            timestamp=start + timedelta(hours=2),
            open=Decimal("2710"),
            high=Decimal("2712"),
            low=Decimal("2695"),
            close=Decimal("2701"),
            volume=Decimal("150"),
        ),
        OHLCVBar(
            timestamp=start + timedelta(hours=3),
            open=Decimal("2701"),
            high=Decimal("2711"),
            low=Decimal("2700"),
            close=Decimal("2709"),
            volume=Decimal("250"),
        ),
    ]
    resampled = resample_1h_to_4h(four_1h)
    assert len(resampled) == 1
    assert resampled[0].open == Decimal("2700")
    assert resampled[0].high == Decimal("2715")
    assert resampled[0].low == Decimal("2695")
    assert resampled[0].close == Decimal("2709")
    assert resampled[0].volume == Decimal("700")

    closes = [Decimal("2650") + Decimal(i) * Decimal("1.5") for i in range(64)]
    bars = _bars_from_closes(closes)
    chart = analyze_multi_timeframe_chart(bars, bars, bars)
    assert set(chart.timeframes.keys()) == {"1H", "4H", "Daily"}
    assert chart.candidate_invalidation < chart.breakout_level < chart.target_level


def test_indicator_insufficient_bars_guard() -> None:
    """Short bar sequences raise ValueError rather than failing silently."""
    with pytest.raises(ValueError):
        calculate_ema_series([Decimal("100")] * 10, period=52)
    with pytest.raises(ValueError):
        calculate_atr_14(_bars_from_closes([Decimal("100")] * 5))
