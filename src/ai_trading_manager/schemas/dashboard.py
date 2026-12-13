"""Pydantic v2 schemas matching the XAU/USD Command Center REST API contract."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_trading_manager.schemas.calendar import EconomicEvent


class HealthResponse(BaseModel):
    """Health check response."""

    status: Literal["ok"]
    database: Literal["connected"]


class CrossAssetQuoteDTO(BaseModel):
    """Cross-asset ticker quote for Market Pulse."""

    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    change_pct: str = Field(serialization_alias="changePct")
    direction: Literal["up", "down", "flat"]


class AnomalyAlertDTO(BaseModel):
    """Cross-asset anomaly detection payload."""

    model_config = ConfigDict(populate_by_name=True)

    detected: bool
    label: str
    corr_xau_dxy: str = Field(serialization_alias="corrXauDxy")


class TimeframeSignalDTO(BaseModel):
    """Multi-timeframe deterministic MACD & EMA 52 signal row."""

    model_config = ConfigDict(populate_by_name=True)

    timeframe: Literal["1H", "4H", "Daily"]
    macd_status: str = Field(serialization_alias="macdStatus")
    ema52_level: str = Field(serialization_alias="ema52Level")
    bullish: bool


class EngineMetricsResponse(BaseModel):
    """GET /api/v1/engine/metrics response consumed by the frontend dashboard."""

    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    spot_price: str = Field(serialization_alias="spotPrice")
    trading_date: str = Field(serialization_alias="tradingDate")
    risk_budget_pct: str = Field(serialization_alias="riskBudgetPct")
    risk_budget_usd: str = Field(serialization_alias="riskBudgetUsd")
    atr14: str
    hard_invalidation_level: str = Field(serialization_alias="hardInvalidationLevel")
    max_position_size_oz: str = Field(serialization_alias="maxPositionSizeOz")
    max_position_size_lots: str = Field(serialization_alias="maxPositionSizeLots")
    telegram_connected: bool = Field(serialization_alias="telegramConnected")
    last_poll_time: str = Field(serialization_alias="lastPollTime")
    cross_assets: list[CrossAssetQuoteDTO] = Field(serialization_alias="crossAssets")
    anomaly_alert: AnomalyAlertDTO = Field(serialization_alias="anomalyAlert")
    chart_signals: list[TimeframeSignalDTO] = Field(serialization_alias="chartSignals")


class MacroMetricsDTO(BaseModel):
    """Macro analyst structured metrics."""

    model_config = ConfigDict(populate_by_name=True)

    ust30y_yield: str = Field(serialization_alias="ust30yYield")
    rate_cut_prob_pct: str = Field(serialization_alias="rateCutProbPct")
    regime_tag: str = Field(serialization_alias="regimeTag")


class SentimentMetricsDTO(BaseModel):
    """Sentiment & Price-in analyst metrics."""

    model_config = ConfigDict(populate_by_name=True)

    cot_net_long: str = Field(serialization_alias="cotNetLong")
    etf_flows_usd: str = Field(serialization_alias="etfFlowsUsd")
    price_in_score: int = Field(ge=0, le=100, serialization_alias="priceInScore")
    price_in_label: str = Field(serialization_alias="priceInLabel")


class ReviewerSummaryDTO(BaseModel):
    """Next-day Reviewer post-mortem summary."""

    model_config = ConfigDict(populate_by_name=True)

    thesis_accuracy_score: str = Field(serialization_alias="thesisAccuracyScore")
    new_lesson_chip: str = Field(serialization_alias="newLessonChip")


class ScenarioCardDTO(BaseModel):
    """Conditional If-Then scenario card for Today's Playbook."""

    model_config = ConfigDict(populate_by_name=True)

    code: Literal["A", "B", "C", "HEDGE"]
    title: str
    badge: str
    variant: Literal["emerald", "cyan", "coral", "amber"]
    condition: str
    target_price: str | None = Field(default=None, serialization_alias="targetPrice")
    watch_zone: str | None = Field(default=None, serialization_alias="watchZone")
    confirmation_note: str | None = Field(default=None, serialization_alias="confirmationNote")
    invalidation_level: str | None = Field(default=None, serialization_alias="invalidationLevel")
    max_position_size: str | None = Field(default=None, serialization_alias="maxPositionSize")
    action_text: str | None = Field(default=None, serialization_alias="actionText")
    added_by: str | None = Field(default=None, serialization_alias="addedBy")


class PriceLadderDTO(BaseModel):
    """Deterministic Decimal price ladder levels (exact 4dp strings, never floats)."""

    model_config = ConfigDict(populate_by_name=True)

    stop_loss: str = Field(serialization_alias="stopLoss")
    pullback_low: str = Field(serialization_alias="pullbackLow")
    pullback_high: str = Field(serialization_alias="pullbackHigh")
    spot: str
    breakout: str
    tp1: str
    tp2: str


class PlaybookTodayResponse(BaseModel):
    """GET /api/v1/playbooks/today response consumed by the frontend dashboard."""

    model_config = ConfigDict(populate_by_name=True)

    playbook_id: int = Field(serialization_alias="playbookId")
    trading_date: str = Field(serialization_alias="tradingDate")
    symbol: str
    status: str
    stage_timestamp_label: str = Field(serialization_alias="stageTimestampLabel")
    revision_round: int = Field(serialization_alias="revisionRound")
    red_team_verdict: Literal["APPROVED", "REJECTED"] = Field(serialization_alias="redTeamVerdict")
    news_catalysts: list[str] = Field(serialization_alias="newsCatalysts")
    macro_metrics: MacroMetricsDTO = Field(serialization_alias="macroMetrics")
    sentiment_metrics: SentimentMetricsDTO = Field(serialization_alias="sentimentMetrics")
    strategist_summary: str = Field(serialization_alias="strategistSummary")
    red_team_loop_label: str = Field(serialization_alias="redTeamLoopLabel")
    reviewer_summary: ReviewerSummaryDTO = Field(serialization_alias="reviewerSummary")
    max_position_size_oz: str = Field(serialization_alias="maxPositionSizeOz")
    max_position_size_lots: str = Field(serialization_alias="maxPositionSizeLots")
    high_impact_events: list[EconomicEvent] = Field(
        default_factory=list,
        serialization_alias="highImpactEvents",
    )
    price_ladder: PriceLadderDTO = Field(serialization_alias="priceLadder")
    scenarios: list[ScenarioCardDTO]
    node_payloads: dict[str, dict[str, Any]] = Field(serialization_alias="nodePayloads")


class BotNotifyRequest(BaseModel):
    """POST /api/v1/bot/notify request payload."""

    playbook_id: int
    symbol: str
    status: str
    invalidation_level: str
    max_position_size: str


class BotNotifyResponse(BaseModel):
    """POST /api/v1/bot/notify response payload."""

    dispatched: bool
    mode: Literal["telegram", "dry_run"]
    message: str
    timestamp_utc: datetime


class LessonRuleResponse(BaseModel):
    """GET /api/v1/lessons item response."""

    id: int
    symbol: str
    category: str
    rule_text: str
    confidence_weight: int
    is_active: bool
    created_at: datetime


class EquityCurvePointDTO(BaseModel):
    """Single chronological trade point on the Manager cumulative R curve."""

    model_config = ConfigDict(populate_by_name=True)

    date: str
    playbook_id: int = Field(serialization_alias="playbookId")
    outcome: str
    trade_r: str = Field(serialization_alias="tradeR")
    cumulative_r: str = Field(serialization_alias="cumulativeR")


class PerformanceSummaryResponse(BaseModel):
    """GET /api/v1/analytics/performance aggregated Manager win-rate & R stats."""

    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    win_rate: str = Field(serialization_alias="winRate")
    total_triggered: int = Field(serialization_alias="totalTriggered")
    wins: int
    losses: int
    open_or_expired: int = Field(serialization_alias="openOrExpired")
    no_trade_count: int = Field(serialization_alias="noTradeCount")
    net_r: str = Field(serialization_alias="netR")
    avg_win_r: str = Field(serialization_alias="avgWinR")
    guardrail_saves: int = Field(serialization_alias="guardrailSaves")
    equity_curve: list[EquityCurvePointDTO] = Field(serialization_alias="equityCurve")
