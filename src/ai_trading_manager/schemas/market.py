"""Pydantic v2 DTOs for deterministic market feed, correlations, and multi-TF indicators."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

TimeframeKey = Literal["1H", "4H", "Daily"]
MatrixTimeframeKey = Literal[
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
]
ResonanceTierKey = Literal[
    "MACRO_BIAS",
    "INTRADAY_SWING",
    "TRANSITION",
    "EXECUTION_TRIGGER",
]
SourceStatus = Literal["LIVE", "FALLBACK"]
MacdCrossState = Literal[
    "GOLDEN_CROSS_ABOVE_ZERO",
    "GOLDEN_CROSS_BELOW_ZERO",
    "DEATH_CROSS_ABOVE_ZERO",
    "DEATH_CROSS_BELOW_ZERO",
    "BULLISH_ABOVE_ZERO",
    "BEARISH_BELOW_ZERO",
    "NEUTRAL",
]
DivergenceState = Literal["BULLISH_DIVERGENCE", "BEARISH_DIVERGENCE", "NONE"]


class OHLCVBar(BaseModel):
    """Single OHLCV candlestick bar with exact Decimal pricing."""

    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal = Decimal("0")


class AssetSeries(BaseModel):
    """Single cross-asset price series fetched from market data feed."""

    logical_symbol: str
    ticker: str
    latest_price: Decimal
    change_pct: Decimal
    bars: list[OHLCVBar]
    source_status: SourceStatus


class MarketFeedBundle(BaseModel):
    """Aggregated cross-asset daily quotes and Gold multi-timeframe OHLCV bars."""

    fetched_at: datetime
    source_status: SourceStatus
    fallback_reason: str | None = None
    daily_assets: dict[str, AssetSeries]
    gold_15m_bars: list[OHLCVBar] = Field(default_factory=list)
    gold_1h_bars: list[OHLCVBar]
    gold_4h_bars: list[OHLCVBar]
    gold_1d_bars: list[OHLCVBar]


class CorrelationPulseOutput(BaseModel):
    """Deterministic Market Pulse cross-asset correlation & anomaly output."""

    trading_date: date
    symbol: str = "XAUUSD"
    source_status: SourceStatus
    asset_prices: dict[str, Decimal]
    asset_changes_pct: dict[str, Decimal]
    corr_xau_dxy: Decimal
    corr_xau_btc: Decimal
    corr_xau_equities: Decimal
    anomaly_detected: bool
    anomaly_tags: list[str] = Field(default_factory=list)
    anomaly_label: str
    correlation_haircut: Decimal


class MacdSnapshot(BaseModel):
    """MACD (12, 26, 9) zero-line cross and divergence classification."""

    macd_line: Decimal
    signal_line: Decimal
    histogram: Decimal
    cross_state: MacdCrossState
    divergence: DivergenceState
    summary_label: str


class TimeframeIndicatorOutput(BaseModel):
    """Deterministic technical indicator snapshot for one timeframe."""

    timeframe: TimeframeKey
    latest_close: Decimal
    ema_52: Decimal
    ema_52_bias: Literal["SUPPORT", "RESISTANCE", "AT_LEVEL"]
    ema_52_deviation_pct: Decimal
    atr_14: Decimal
    macd: MacdSnapshot
    bullish: bool


class MatrixTimeframeOutput(BaseModel):
    """Deterministic indicator snapshot for one timeframe in the 18-TF matrix."""

    timeframe: MatrixTimeframeKey
    tier: ResonanceTierKey
    bar_count: int
    latest_close: Decimal
    ema_52: Decimal
    ema_52_bias: Literal["SUPPORT", "RESISTANCE", "AT_LEVEL"]
    ema_52_deviation_pct: Decimal
    atr_14: Decimal
    macd: MacdSnapshot
    bullish: bool


class ResonanceTierSummary(BaseModel):
    """Deterministic alignment rollup for one of the 4 timeframe resonance tiers."""

    tier: ResonanceTierKey
    label: str
    timeframes: list[MatrixTimeframeKey]
    total_count: int
    bullish_count: int
    bearish_count: int
    alignment_label: str
    active_divergences: list[str] = Field(default_factory=list)


class MultiTimeframeChartOutput(BaseModel):
    """Aggregated 1H / 4H / Daily + 18-timeframe matrix indicator output."""

    symbol: str = "XAUUSD"
    computed_at: datetime
    timeframes: dict[TimeframeKey, TimeframeIndicatorOutput]
    matrix: list[MatrixTimeframeOutput] = Field(default_factory=list)
    tiers: list[ResonanceTierSummary] = Field(default_factory=list)
    confluence_summary: str = ""
    primary_atr_14: Decimal
    candidate_invalidation: Decimal
    breakout_level: Decimal
    target_level: Decimal
    pullback_low: Decimal
    pullback_high: Decimal


class EngineRefreshResponse(BaseModel):
    """POST /api/v1/engine/refresh response payload."""

    refreshed_at_utc: datetime
    source_status: SourceStatus
    fallback_reason: str | None = None
    playbook_id: int
    spot_price: str
    atr_14: str
    invalidation_level: str
    max_position_size_oz: str
    anomaly_detected: bool
    anomaly_tags: list[str]
