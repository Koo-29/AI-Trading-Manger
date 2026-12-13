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
    MatrixTimeframeKey,
    MatrixTimeframeOutput,
    MultiTimeframeChartOutput,
    OHLCVBar,
    ResonanceTierKey,
    ResonanceTierSummary,
    TimeframeIndicatorOutput,
    TimeframeKey,
)

PRICE_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")
ZERO = Decimal("0")
ONE = Decimal("1")
TWO = Decimal("2")
HUNDRED = Decimal("100")

CANONICAL_MATRIX_TIMEFRAMES: tuple[MatrixTimeframeKey, ...] = (
    "15m",
    "30m",
    "45m",
    "1hr",
    "90m",
    "2hr",
    "3hr",
    "4hr",
    "6hr",
    "8hr",
    "12hr",
    "1d",
    "2d",
    "3d",
    "4d",
    "5d",
    "8d",
    "1w",
)

TIER_DEFINITIONS: tuple[tuple[ResonanceTierKey, str, tuple[MatrixTimeframeKey, ...]], ...] = (
    ("MACRO_BIAS", "Macro Bias", ("1w", "8d", "5d", "4d", "3d", "2d", "1d")),
    ("INTRADAY_SWING", "Intraday Swing", ("12hr", "8hr", "6hr", "4hr", "3hr", "2hr")),
    ("TRANSITION", "Transition", ("1hr", "90m")),
    ("EXECUTION_TRIGGER", "Execution Trigger", ("45m", "30m", "15m")),
)

TIMEFRAME_TO_TIER: dict[MatrixTimeframeKey, ResonanceTierKey] = {
    tf: tier_key for tier_key, _label, tfs in TIER_DEFINITIONS for tf in tfs
}


def resample_bars(bars: Sequence[OHLCVBar], group_size: int) -> list[OHLCVBar]:
    """Deterministically aggregate consecutive groups of `group_size` OHLCV bars."""
    if group_size <= 0:
        raise ValueError("group_size must be strictly positive")
    if not bars:
        return []
    if group_size == 1:
        return list(bars)

    resampled: list[OHLCVBar] = []
    for idx in range(0, len(bars), group_size):
        chunk = bars[idx : idx + group_size]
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


def resample_1h_to_4h(bars_1h: Sequence[OHLCVBar]) -> list[OHLCVBar]:
    """Aggregate consecutive groups of up to 4 hourly bars into 4H OHLCV bars."""
    return resample_bars(bars_1h, 4)


def resample_daily_to_weekly(bars_1d: Sequence[OHLCVBar]) -> list[OHLCVBar]:
    """Aggregate daily OHLCV bars into UTC Monday-Friday ISO calendar weeks."""
    if not bars_1d:
        return []

    buckets: dict[tuple[int, int], list[OHLCVBar]] = {}
    for bar in sorted(bars_1d, key=lambda item: item.timestamp):
        iso = bar.timestamp.astimezone(UTC).isocalendar()
        week_key = (iso.year, iso.week)
        buckets.setdefault(week_key, []).append(bar)

    weekly: list[OHLCVBar] = []
    for week_bars in buckets.values():
        weekly.append(
            OHLCVBar(
                timestamp=week_bars[-1].timestamp,
                open=week_bars[0].open,
                high=max(bar.high for bar in week_bars),
                low=min(bar.low for bar in week_bars),
                close=week_bars[-1].close,
                volume=sum((bar.volume for bar in week_bars), ZERO),
            )
        )
    return weekly


def build_18_timeframe_bars(
    bars_15m: Sequence[OHLCVBar],
    bars_1h: Sequence[OHLCVBar],
    bars_1d: Sequence[OHLCVBar],
) -> dict[MatrixTimeframeKey, list[OHLCVBar]]:
    """Deterministically resample 3 base series (15m, 1h, 1d) into all 18 timeframes."""
    return {
        "15m": resample_bars(bars_15m, 1),
        "30m": resample_bars(bars_15m, 2),
        "45m": resample_bars(bars_15m, 3),
        "1hr": resample_bars(bars_1h, 1),
        "90m": resample_bars(bars_15m, 6),
        "2hr": resample_bars(bars_1h, 2),
        "3hr": resample_bars(bars_1h, 3),
        "4hr": resample_bars(bars_1h, 4),
        "6hr": resample_bars(bars_1h, 6),
        "8hr": resample_bars(bars_1h, 8),
        "12hr": resample_bars(bars_1h, 12),
        "1d": resample_bars(bars_1d, 1),
        "2d": resample_bars(bars_1d, 2),
        "3d": resample_bars(bars_1d, 3),
        "4d": resample_bars(bars_1d, 4),
        "5d": resample_bars(bars_1d, 5),
        "8d": resample_bars(bars_1d, 8),
        "1w": resample_daily_to_weekly(bars_1d),
    }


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


def _compute_core_indicators(
    timeframe_label: str,
    bars: Sequence[OHLCVBar],
) -> tuple[
    Decimal,
    Decimal,
    Literal["SUPPORT", "RESISTANCE", "AT_LEVEL"],
    Decimal,
    Decimal,
    MacdSnapshot,
    bool,
]:
    """Shared Decimal EMA52/ATR14/MACD calculation for both legacy and 18-TF matrix rows."""
    if len(bars) < 52:
        raise ValueError(f"Need at least 52 bars for {timeframe_label} indicators, got {len(bars)}")

    closes = [bar.close for bar in bars]
    latest_close = closes[-1].quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
    ema_52 = calculate_ema_52(closes)
    atr_14 = calculate_atr_14(bars, period=14)
    macd = calculate_macd(closes, timeframe_label=timeframe_label)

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
    return latest_close, ema_52, ema_bias, deviation_pct, atr_14, macd, bullish


def compute_timeframe_indicators(
    timeframe: TimeframeKey,
    bars: Sequence[OHLCVBar],
) -> TimeframeIndicatorOutput:
    """Compute EMA 52, ATR(14), and MACD(12, 26, 9) for a single legacy timeframe."""
    latest_close, ema_52, ema_bias, deviation_pct, atr_14, macd, bullish = _compute_core_indicators(
        timeframe, bars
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


def compute_matrix_indicators(
    bars_15m: Sequence[OHLCVBar],
    bars_1h: Sequence[OHLCVBar],
    bars_1d: Sequence[OHLCVBar],
) -> tuple[list[MatrixTimeframeOutput], list[ResonanceTierSummary], str]:
    """Compute 18-timeframe matrix indicators, 4 tier rollups, and confluence summary."""
    resampled = build_18_timeframe_bars(bars_15m=bars_15m, bars_1h=bars_1h, bars_1d=bars_1d)
    matrix: list[MatrixTimeframeOutput] = []
    by_tf: dict[MatrixTimeframeKey, MatrixTimeframeOutput] = {}

    for tf in CANONICAL_MATRIX_TIMEFRAMES:
        tf_bars = resampled[tf]
        if len(tf_bars) < 52:
            continue
        latest_close, ema_52, ema_bias, deviation_pct, atr_14, macd, bullish = (
            _compute_core_indicators(tf, tf_bars)
        )
        row = MatrixTimeframeOutput(
            timeframe=tf,
            tier=TIMEFRAME_TO_TIER[tf],
            bar_count=len(tf_bars),
            latest_close=latest_close,
            ema_52=ema_52,
            ema_52_bias=ema_bias,
            ema_52_deviation_pct=deviation_pct,
            atr_14=atr_14,
            macd=macd,
            bullish=bullish,
        )
        matrix.append(row)
        by_tf[tf] = row

    tiers: list[ResonanceTierSummary] = []
    summary_parts: list[str] = []
    for tier_key, label, tier_tfs in TIER_DEFINITIONS:
        present_rows = [by_tf[tf] for tf in tier_tfs if tf in by_tf]
        total = len(present_rows)
        bullish_count = sum(1 for row in present_rows if row.bullish)
        bearish_count = total - bullish_count
        divs = [
            f"{row.timeframe}:{row.macd.divergence.replace('_DIVERGENCE', '').title()}"
            for row in present_rows
            if row.macd.divergence != "NONE"
        ]

        if total == 0:
            alignment_label = "UNAVAILABLE (0/0)"
        elif bullish_count * 3 >= total * 2:
            alignment_label = f"BULLISH ({bullish_count}/{total})"
        elif bearish_count * 3 >= total * 2:
            alignment_label = f"BEARISH ({bearish_count}/{total})"
        else:
            alignment_label = f"MIXED ({bullish_count}/{total})"

        tiers.append(
            ResonanceTierSummary(
                tier=tier_key,
                label=label,
                timeframes=[row.timeframe for row in present_rows],
                total_count=total,
                bullish_count=bullish_count,
                bearish_count=bearish_count,
                alignment_label=alignment_label,
                active_divergences=divs,
            )
        )
        if total > 0:
            div_suffix = f" [Div: {', '.join(divs)}]" if divs else ""
            summary_parts.append(f"{label}: {alignment_label}{div_suffix}")

    return matrix, tiers, " | ".join(summary_parts)


def analyze_multi_timeframe_chart(
    bars_1h: Sequence[OHLCVBar],
    bars_4h: Sequence[OHLCVBar],
    bars_1d: Sequence[OHLCVBar],
    computed_at: datetime | None = None,
    bars_15m: Sequence[OHLCVBar] | None = None,
) -> MultiTimeframeChartOutput:
    """Compute 1H / 4H / Daily + 18-timeframe matrix indicators and execution levels."""
    tf_1h = compute_timeframe_indicators("1H", bars_1h)
    tf_4h = compute_timeframe_indicators("4H", bars_4h)
    tf_daily = compute_timeframe_indicators("Daily", bars_1d)
    matrix, tiers, confluence_summary = compute_matrix_indicators(
        bars_15m=bars_15m or (),
        bars_1h=bars_1h,
        bars_1d=bars_1d,
    )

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
        matrix=matrix,
        tiers=tiers,
        confluence_summary=confluence_summary,
        primary_atr_14=primary_atr,
        candidate_invalidation=candidate_invalidation,
        breakout_level=breakout_level,
        target_level=target_level,
        pullback_low=pullback_low,
        pullback_high=pullback_high,
    )
