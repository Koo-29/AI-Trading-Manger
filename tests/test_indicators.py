"""Deterministic Decimal unit tests for engine/indicators.py."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from ai_trading_manager.engine.indicators import (
    CANONICAL_MATRIX_TIMEFRAMES,
    analyze_multi_timeframe_chart,
    build_18_timeframe_bars,
    calculate_atr_14,
    calculate_ema_52,
    calculate_ema_series,
    calculate_macd,
    compute_timeframe_indicators,
    resample_1h_to_4h,
    resample_bars,
    resample_daily_to_weekly,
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


def _weekday_daily_bars(
    count: int,
    start_price: Decimal = Decimal("2500.0000"),
    *,
    accelerating: bool = False,
) -> list[OHLCVBar]:
    """Generate ascending Mon-Fri daily bars ending before 2026-12-14."""
    start = datetime(2025, 1, 6, 0, 0, tzinfo=UTC)  # Monday
    bars: list[OHLCVBar] = []
    cursor = start
    curr_price = start_price
    while len(bars) < count:
        if cursor.weekday() < 5:
            idx = len(bars)
            step = (
                Decimal("1.0000") + (Decimal(idx) * Decimal("0.0150"))
                if accelerating
                else Decimal("1.5000")
            )
            curr_price = start_price if idx == 0 else curr_price + step
            open_px = curr_price - Decimal("1.0000")
            bars.append(
                OHLCVBar(
                    timestamp=cursor,
                    open=open_px,
                    high=curr_price + Decimal("5.0000"),
                    low=open_px - Decimal("4.0000"),
                    close=curr_price,
                    volume=Decimal("1000"),
                )
            )
        cursor += timedelta(days=1)
    return bars


def test_resample_bars_and_daily_to_weekly_iso_calendar() -> None:
    """Generic resample_bars and ISO week aggregation preserve exact Decimal OHLCV."""
    bars_15m = _bars_from_closes(
        [Decimal("2700") + Decimal(i) for i in range(6)],
        step=timedelta(minutes=15),
    )
    bars_45m = resample_bars(bars_15m, 3)
    assert len(bars_45m) == 2
    assert bars_45m[0].open == bars_15m[0].open
    assert bars_45m[0].high == max(bar.high for bar in bars_15m[:3])
    assert bars_45m[0].low == min(bar.low for bar in bars_15m[:3])
    assert bars_45m[0].close == bars_15m[2].close
    assert bars_45m[0].volume == Decimal("3000")

    with pytest.raises(ValueError):
        resample_bars(bars_15m, 0)

    # 10 weekday bars starting Monday -> exactly 2 ISO calendar weeks (5 daily bars per week).
    ten_days = _weekday_daily_bars(10)
    weekly = resample_daily_to_weekly(ten_days)
    assert len(weekly) == 2
    assert weekly[0].open == ten_days[0].open
    assert weekly[0].high == max(bar.high for bar in ten_days[:5])
    assert weekly[0].low == min(bar.low for bar in ten_days[:5])
    assert weekly[0].close == ten_days[4].close
    assert weekly[0].volume == Decimal("5000")
    assert weekly[1].open == ten_days[5].open
    assert weekly[1].close == ten_days[9].close


def test_full_18_timeframe_matrix_depth_and_tiered_resonance() -> None:
    """3-base-feed (450x15m, 720x1h, 500x1d) produces >=52 bars across all 18 TFs."""
    bars_15m = _bars_from_closes(
        [Decimal("2650") + Decimal(i) * Decimal("0.20") for i in range(450)],
        step=timedelta(minutes=15),
    )
    bars_1h = _bars_from_closes(
        [Decimal("2600") + Decimal(i) * Decimal("0.35") for i in range(720)],
        step=timedelta(hours=1),
    )
    bars_1d = _weekday_daily_bars(500, accelerating=True)
    bars_4h = resample_1h_to_4h(bars_1h)

    tf_bars = build_18_timeframe_bars(bars_15m=bars_15m, bars_1h=bars_1h, bars_1d=bars_1d)
    assert tuple(tf_bars.keys()) == CANONICAL_MATRIX_TIMEFRAMES
    assert len(tf_bars["90m"]) == 75
    assert len(tf_bars["12hr"]) == 60
    assert len(tf_bars["8d"]) == 63
    assert len(tf_bars["1w"]) == 100
    for tf in CANONICAL_MATRIX_TIMEFRAMES:
        assert len(tf_bars[tf]) >= 52, f"{tf} bar count too low: {len(tf_bars[tf])}"

    chart = analyze_multi_timeframe_chart(
        bars_1h=bars_1h,
        bars_4h=bars_4h,
        bars_1d=bars_1d,
        bars_15m=bars_15m,
    )
    assert [row.timeframe for row in chart.matrix] == list(CANONICAL_MATRIX_TIMEFRAMES)
    by_tf = {row.timeframe: row for row in chart.matrix}
    for check_tf in ("45m", "90m", "3hr", "6hr", "8hr", "12hr", "2d", "3d", "4d", "5d", "8d", "1w"):
        assert check_tf in by_tf
        assert isinstance(by_tf[check_tf].ema_52, Decimal)
        assert isinstance(by_tf[check_tf].macd.histogram, Decimal)
        assert by_tf[check_tf].bar_count >= 52
        assert by_tf[check_tf].bullish is True

    assert [tier.tier for tier in chart.tiers] == [
        "MACRO_BIAS",
        "INTRADAY_SWING",
        "TRANSITION",
        "EXECUTION_TRIGGER",
    ]
    assert chart.tiers[0].bullish_count == 7
    assert chart.tiers[1].bullish_count == 6
    assert chart.tiers[2].bullish_count == 2
    assert chart.tiers[3].bullish_count == 3
    assert "Macro Bias: BULLISH (7/7)" in chart.confluence_summary
    assert "Execution Trigger: BULLISH (3/3)" in chart.confluence_summary
