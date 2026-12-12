"""Deterministic Multi-Timeframe Technical Indicators Engine (Zero LLM, Decimal-only).

Computes MACD(12, 26, 9) zero-line crosses & divergences, EMA 52 support/resistance levels,
and Wilder's ATR(14) across 1H, 4H, and Daily timeframes using pure `decimal.Decimal`.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from ai_trading_manager.schemas.market import (
    DivergenceState,
    MacdCrossState,
    MacdSnapshot,
    MultiTimeframeChartOutput,
    OHLCVBar,
    TimeframeIndicatorOutput,
    TimeframeKey,
)

PRICE_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")
ZERO = Decimal("0")
ONE = Decimal("1")
TWO = Decimal("2")
HUNDRED = Decimal("100")


def resample_1h_to_4h(bars_1h: Sequence[OHLCVBar]) -> list[OHLCVBar]:
    """Aggregate consecutive groups of up to 4 hourly bars into 4H OHLCV bars."""
    if not bars_1h:
        return []
    resampled: list[OHLCVBar] = []
    for idx in range(0, len(bars_1h), 4):
        chunk = bars_1h[idx : idx + 4]
        resampled.append(
            OHLCVBar(
                timestamp=chunk[-1].timestamp,
                open=chunk[0].open,
                high=max(bar.high for bar in chunk),
                low=min(bar.low for bar in chunk),
                close=chunk[-1].close,
                volume=sum((bar.volume for bar in chunk), ZERO),
            )
        )
    return resampled


def calculate_ema_series(closes: Sequence[Decimal], period: int) -> list[Decimal]:
    """Calculate Exponential Moving Average series seeded with SMA of first `period` closes."""
    if period <= 0:
        raise ValueError("EMA period must be strictly positive")
    if len(closes) < period:
        raise ValueError(f"Need at least {period} closes for EMA({period}), got {len(closes)}")

    sma_seed = sum(closes[:period], ZERO) / Decimal(period)
    multiplier = TWO / Decimal(period + 1)

    ema_values: list[Decimal] = [sma_seed]
    prev_ema = sma_seed
    for price in closes[period:]:
        curr_ema = ((price - prev_ema) * multiplier) + prev_ema
        ema_values.append(curr_ema)
        prev_ema = curr_ema
    return ema_values


def calculate_ema_52(closes: Sequence[Decimal]) -> Decimal:
    """Compute the latest EMA 52 level quantized to 4 decimal places."""
    series = calculate_ema_series(closes, period=52)
    return series[-1].quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def calculate_atr_14(bars: Sequence[OHLCVBar], period: int = 14) -> Decimal:
    """Compute Wilder's Average True Range ATR(14) using pure Decimal arithmetic."""
    if period <= 0:
        raise ValueError("ATR period must be strictly positive")
    if len(bars) < period + 1:
        raise ValueError(f"Need at least {period + 1} bars for ATR({period}), got {len(bars)}")

    true_ranges: list[Decimal] = []
    for idx in range(1, len(bars)):
        curr = bars[idx]
        prev_close = bars[idx - 1].close
        tr = max(
            curr.high - curr.low,
            abs(curr.high - prev_close),
            abs(curr.low - prev_close),
        )
        true_ranges.append(tr)

    period_dec = Decimal(period)
    prev_atr = sum(true_ranges[:period], ZERO) / period_dec
    for tr in true_ranges[period:]:
        prev_atr = ((prev_atr * Decimal(period - 1)) + tr) / period_dec

    return prev_atr.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _format_macd_summary(
    timeframe: str,
    cross_state: MacdCrossState,
    divergence: DivergenceState,
) -> str:
    """Format a concise human-readable MACD label for UI and logs."""
    base_labels: dict[MacdCrossState, str] = {
        "GOLDEN_CROSS_ABOVE_ZERO": f"{timeframe} Golden Cross Above Zero",
        "GOLDEN_CROSS_BELOW_ZERO": f"{timeframe} Golden Cross Below Zero",
        "DEATH_CROSS_ABOVE_ZERO": f"{timeframe} Death Cross Above Zero",
        "DEATH_CROSS_BELOW_ZERO": f"{timeframe} Death Cross Below Zero",
        "BULLISH_ABOVE_ZERO": f"{timeframe} Bullish Above Zero",
        "BEARISH_BELOW_ZERO": f"{timeframe} Bearish Below Zero",
        "NEUTRAL": f"{timeframe} Momentum Neutral",
    }
    label = base_labels[cross_state]
    if divergence == "BULLISH_DIVERGENCE":
        return f"{label} (Bullish Div)"
    if divergence == "BEARISH_DIVERGENCE":
        return f"{label} (Bearish Div)"
    return label


def calculate_macd(
    closes: Sequence[Decimal],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    timeframe_label: str = "",
) -> MacdSnapshot:
    """Compute MACD(12, 26, 9), zero-line cross state, and price/MACD divergence."""
    if fast <= 0 or slow <= fast or signal <= 0:
        raise ValueError("Invalid MACD parameters: require 0 < fast < slow and signal > 0")
    min_bars = slow + signal
    if len(closes) < min_bars:
        raise ValueError(f"Need at least {min_bars} closes for MACD, got {len(closes)}")

    ema_fast = calculate_ema_series(closes, period=fast)
    ema_slow = calculate_ema_series(closes, period=slow)
    aligned_fast = ema_fast[slow - fast :]

    macd_series = [f - s for f, s in zip(aligned_fast, ema_slow, strict=True)]
    signal_series = calculate_ema_series(macd_series, period=signal)
    macd_aligned = macd_series[signal - 1 :]

    curr_macd = macd_aligned[-1]
    curr_signal = signal_series[-1]
    curr_hist = curr_macd - curr_signal

    cross_state: MacdCrossState
    if len(macd_aligned) >= 2:
        prev_macd = macd_aligned[-2]
        prev_signal = signal_series[-2]
        if prev_macd <= prev_signal and curr_macd > curr_signal:
            cross_state = (
                "GOLDEN_CROSS_ABOVE_ZERO" if curr_macd >= ZERO else "GOLDEN_CROSS_BELOW_ZERO"
            )
        elif prev_macd >= prev_signal and curr_macd < curr_signal:
            cross_state = (
                "DEATH_CROSS_ABOVE_ZERO" if curr_macd >= ZERO else "DEATH_CROSS_BELOW_ZERO"
            )
        elif curr_macd > ZERO and curr_macd >= curr_signal:
            cross_state = "BULLISH_ABOVE_ZERO"
        elif curr_macd < ZERO and curr_macd <= curr_signal:
            cross_state = "BEARISH_BELOW_ZERO"
        else:
            cross_state = "NEUTRAL"
    elif curr_macd > ZERO and curr_macd >= curr_signal:
        cross_state = "BULLISH_ABOVE_ZERO"
    elif curr_macd < ZERO and curr_macd <= curr_signal:
        cross_state = "BEARISH_BELOW_ZERO"
    else:
        cross_state = "NEUTRAL"

    divergence: DivergenceState = "NONE"
    lookback = min(20, len(macd_aligned))
    if lookback >= 6:
        price_window = closes[-lookback:]
        macd_window = macd_aligned[-lookback:]
        mid = lookback // 2
        early_price_high = max(price_window[:mid])
        recent_price_high = max(price_window[mid:])
        early_macd_high = max(macd_window[:mid])
        recent_macd_high = max(macd_window[mid:])

        early_price_low = min(price_window[:mid])
        recent_price_low = min(price_window[mid:])
        early_macd_low = min(macd_window[:mid])
        recent_macd_low = min(macd_window[mid:])

        if recent_price_high > early_price_high and recent_macd_high < early_macd_high:
            divergence = "BEARISH_DIVERGENCE"
        elif recent_price_low < early_price_low and recent_macd_low > early_macd_low:
            divergence = "BULLISH_DIVERGENCE"

    prefix = f"{timeframe_label} " if timeframe_label else ""
    summary_label = _format_macd_summary(prefix.strip(), cross_state, divergence).strip()

    return MacdSnapshot(
        macd_line=curr_macd.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        signal_line=curr_signal.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        histogram=curr_hist.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
        cross_state=cross_state,
        divergence=divergence,
        summary_label=summary_label,
    )


def compute_timeframe_indicators(
    timeframe: TimeframeKey,
    bars: Sequence[OHLCVBar],
) -> TimeframeIndicatorOutput:
    """Compute EMA 52, ATR(14), and MACD(12, 26, 9) for a single timeframe."""
    if len(bars) < 52:
        raise ValueError(f"Need at least 52 bars for {timeframe} indicators, got {len(bars)}")

    closes = [bar.close for bar in bars]
    latest_close = closes[-1].quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
    ema_52 = calculate_ema_52(closes)
    atr_14 = calculate_atr_14(bars, period=14)
    macd = calculate_macd(closes, timeframe_label=timeframe)

    if ema_52 > ZERO:
        deviation_pct = (((latest_close - ema_52) / ema_52) * HUNDRED).quantize(
            PCT_QUANT, rounding=ROUND_HALF_UP
        )
    else:
        deviation_pct = ZERO.quantize(PCT_QUANT)

    ema_bias: Literal["SUPPORT", "RESISTANCE", "AT_LEVEL"]
    if abs(deviation_pct) <= Decimal("0.05"):
        ema_bias = "AT_LEVEL"
    elif latest_close > ema_52:
        ema_bias = "SUPPORT"
    else:
        ema_bias = "RESISTANCE"

    bullish_crosses = {
        "GOLDEN_CROSS_ABOVE_ZERO",
        "GOLDEN_CROSS_BELOW_ZERO",
        "BULLISH_ABOVE_ZERO",
    }
    bullish = macd.cross_state in bullish_crosses or (
        latest_close > ema_52 and macd.histogram >= ZERO
    )

    return TimeframeIndicatorOutput(
        timeframe=timeframe,
        latest_close=latest_close,
        ema_52=ema_52,
        ema_52_bias=ema_bias,
        ema_52_deviation_pct=deviation_pct,
        atr_14=atr_14,
        macd=macd,
        bullish=bullish,
    )


def analyze_multi_timeframe_chart(
    bars_1h: Sequence[OHLCVBar],
    bars_4h: Sequence[OHLCVBar],
    bars_1d: Sequence[OHLCVBar],
    computed_at: datetime | None = None,
) -> MultiTimeframeChartOutput:
    """Compute 1H / 4H / Daily technicals and deterministic key execution levels."""
    tf_1h = compute_timeframe_indicators("1H", bars_1h)
    tf_4h = compute_timeframe_indicators("4H", bars_4h)
    tf_daily = compute_timeframe_indicators("Daily", bars_1d)

    primary_atr = tf_4h.atr_14
    latest_close = tf_4h.latest_close
    ema52_4h = tf_4h.ema_52
    recent_4h_high = max(bar.high for bar in bars_4h[-20:])

    pullback_low = min(ema52_4h, latest_close - (primary_atr * Decimal("0.50"))).quantize(
        PRICE_QUANT, rounding=ROUND_HALF_UP
    )
    pullback_high = (pullback_low + (primary_atr * Decimal("0.25"))).quantize(
        PRICE_QUANT, rounding=ROUND_HALF_UP
    )
    candidate_invalidation = (
        min(ema52_4h, latest_close) - (primary_atr * Decimal("1.20"))
    ).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
    breakout_level = max(recent_4h_high, latest_close + (primary_atr * Decimal("0.30"))).quantize(
        PRICE_QUANT, rounding=ROUND_HALF_UP
    )
    target_level = (breakout_level + (primary_atr * Decimal("1.50"))).quantize(
        PRICE_QUANT, rounding=ROUND_HALF_UP
    )

    return MultiTimeframeChartOutput(
        symbol="XAUUSD",
        computed_at=computed_at or datetime.now(UTC),
        timeframes={
            "1H": tf_1h,
            "4H": tf_4h,
            "Daily": tf_daily,
        },
        primary_atr_14=primary_atr,
        candidate_invalidation=candidate_invalidation,
        breakout_level=breakout_level,
        target_level=target_level,
        pullback_low=pullback_low,
        pullback_high=pullback_high,
    )
